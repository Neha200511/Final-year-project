"""
Risk Fusion Engine — Main Orchestrator for Child Safety Monitoring.

Combines all 5 analysis layers (Rule, ML, Context, Behaviour, LLM)
into a unified risk assessment with intelligent alert decisions.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

from backend.monitoring.preprocessing import clean_text, get_conversation_text
from backend.monitoring.rules import RuleEngine
from backend.monitoring.ml_model import MLClassifier
from backend.monitoring.context import ContextAnalyzer
from backend.monitoring.behaviour import BehaviourAnalyzer
from backend.monitoring.llm_analyzer import LLMAnalyzer
from backend.monitoring.multilingual import analyze_multilingual

try:
    from backend.config.settings import settings, get_monitoring_policy
except ImportError:
    # Fallback settings if config not available yet
    class Settings:
        RISK_WEIGHTS = {'rule': 0.20, 'ml': 0.25, 'context': 0.25, 'behaviour': 0.20, 'llm': 0.10}
        RISK_THRESHOLDS = {'safe': 29, 'moderate': 59, 'high': 79, 'critical': 100}
        ALERT_COOLDOWN_MINUTES = 30
        LLM_API_KEY = ''
        LLM_MODEL = 'gpt-4'
        ENVIRONMENT = 'development'
    settings = Settings()
    def get_monitoring_policy(db=None, parent_id=None, child_id=None) -> dict:
        return {
            'sensitivity': 'moderate', 'alert_threshold': 35, 'realtime_alerts': True,
            'alert_cooldown_minutes': 30, 'risk_thresholds': dict(settings.RISK_THRESHOLDS),
            'risk_weights': dict(settings.RISK_WEIGHTS), 'rule_floor_min': 30,
            'ml_conf_min': 0.40, 'rule_boost': 1.0,
        }

try:
    from backend.utils.helpers import generate_uuid, get_severity, format_timestamp
except ImportError:
    import uuid as _uuid
    def generate_uuid() -> str:
        return str(_uuid.uuid4())
    def get_severity(score: int, thresholds: dict = None) -> str:
        t = thresholds or {'safe': 29, 'moderate': 59, 'high': 79, 'critical': 100}
        if score <= t['safe']: return 'SAFE'
        elif score <= t['moderate']: return 'MODERATE'
        elif score <= t['high']: return 'HIGH'
        else: return 'CRITICAL'
    def format_timestamp(dt) -> str:
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)

logger = logging.getLogger(__name__)


class RiskEngine:
    """Main orchestrator that fuses all analysis layers."""

    def __init__(self, db):
        """
        Args:
            db: MongoDB database instance
        """
        self.db = db
        self.rule_engine = RuleEngine()
        self.ml_classifier = MLClassifier()
        self.context_analyzer = ContextAnalyzer()
        self.behaviour_analyzer = BehaviourAnalyzer(db)
        self.llm_analyzer = LLMAnalyzer(
            api_key=getattr(settings, 'LLM_API_KEY', ''),
            model=getattr(settings, 'LLM_MODEL', 'gpt-4'),
        )

    async def analyze_message(self, message: dict,
                               conversation_id: str) -> dict:
        """
        Full multi-layer analysis pipeline.

        Args:
            message: {message_id, conversation_id, sender_id, receiver_id, content, timestamp}
            conversation_id: ID of the conversation

        Returns:
            dict with risk_score, severity, categories, reasons, should_alert,
            layer_scores, alert_data
        """
        content = message.get('content', '')
        if not content or not content.strip():
            return self._empty_result()

        # Step 1: Get prior conversation history from DB (exclude current message to avoid double counting)
        conversation_history = self._get_conversation_history(
            conversation_id, exclude_message_id=message.get('message_id')
        )

        # Step 2: Get participant info & active parent sensitivity policy
        participants = self._get_participants(conversation_id)
        child_id = participants.get('child_id')
        contact_id = participants.get('contact_id')
        contact_name = participants.get('contact_name', 'Unknown')
        policy = get_monitoring_policy(self.db, child_id=child_id)
        safe_max = policy['risk_thresholds']['safe']

        # Step 3: Clean text & detect language/multilingual shadow
        cleaned_content = clean_text(content)
        lang_info = analyze_multilingual(content)
        detected_language = lang_info.get('language', 'en')

        # ===== LAYER 1: Rule Engine =====
        rule_result = self.rule_engine.analyze(content, conversation_history)
        raw_rule_score = rule_result.get('score', 0)
        rule_score = min(100, int(round(raw_rule_score * policy['rule_boost']))) if raw_rule_score > 0 else 0

        # ===== LAYER 2: ML Classification =====
        ml_result = self.ml_classifier.predict(cleaned_content)
        ml_score = ml_result.get('score', 0)

        # Negation safety guard: if RuleEngine found no threat and detected explicit
        # non-violent negation (e.g. "I don't want to hurt myself"), cap uncorroborated ML noise.
        negation_safe = (raw_rule_score == 0 and self.rule_engine.is_safe_negation(content))
        if negation_safe and ml_score > 15:
            ml_score = 15
            ml_result = dict(ml_result)
            ml_result['score'] = 15
            ml_result['category'] = 'SAFE'
            ml_result['is_uncertain'] = True

        # ===== LAYER 3: Context Analysis =====
        context_result = self.context_analyzer.analyze(
            message, conversation_history, participants
        )
        context_score = context_result.get('score', 0)
        context_type = context_result.get('context_type', 'casual')
        if policy['sensitivity'] == 'high' and context_type == 'suspicious':
            context_score = max(context_score, 25)

        # High sensitivity mode: surface subtle/borderline ML threat signals
        # (skip when rule engine is silent and topic is benign academic/entertainment)
        subtle_ml_cat = None
        if policy['sensitivity'] == 'high' and not negation_safe:
            probs = ml_result.get('probabilities', {})
            risky_probs = {k: v for k, v in probs.items() if k != 'SAFE'}
            top_risky_cat = max(risky_probs, key=risky_probs.get) if risky_probs else None
            top_risky_prob = risky_probs.get(top_risky_cat, 0.0) if top_risky_cat else 0.0
            if ml_result.get('category', 'SAFE') != 'SAFE':
                ml_score = max(ml_score, 25)
            elif (
                (raw_rule_score > 0 or context_type not in ('academic', 'entertainment'))
                and ml_result.get('confidence', 1.0) < 0.65
                and top_risky_prob >= 0.25
            ):
                ml_score = max(ml_score, 24)
                subtle_ml_cat = (top_risky_cat, top_risky_prob)

        # Preliminary score (without behaviour and LLM)
        preliminary_score = (
            rule_score * 0.30 + ml_score * 0.35 + context_score * 0.35
        )

        # ===== LAYER 4: Behaviour Analysis =====
        # Merge categories from rule engine and ML (require confidence or rule corroboration)
        merged_categories = dict(rule_result.get('categories', {}))
        ml_confident = (
            ml_result.get('category', 'SAFE') != 'SAFE'
            and (not ml_result.get('is_uncertain', False) or policy['sensitivity'] == 'high')
            and ml_result.get('confidence', 0) >= policy['ml_conf_min']
        )
        if ml_confident or (ml_result.get('category', 'SAFE') != 'SAFE' and rule_score > 0):
            ml_cat = ml_result['category']
            ml_conf = ml_result.get('confidence', 0.5)
            merged_categories[ml_cat] = max(
                merged_categories.get(ml_cat, 0), ml_conf
            )
        elif subtle_ml_cat:
            merged_categories[subtle_ml_cat[0]] = max(
                merged_categories.get(subtle_ml_cat[0], 0), round(subtle_ml_cat[1], 2)
            )

        behaviour_result = self.behaviour_analyzer.analyze(
            conversation_id, preliminary_score, merged_categories
        )
        behaviour_score = behaviour_result.get('score', 0)

        # ===== LAYER 5: LLM Analysis (conditional) =====
        llm_score = 0
        llm_result = {'score': 0, 'available': False, 'categories': [], 'reason': ''}
        llm_used = False

        if preliminary_score >= max(20, safe_max + 1) and self.llm_analyzer.available:
            context_text = get_conversation_text(conversation_history, window=15)
            context_text += f"\n[Latest]: {content}"
            llm_result = await self.llm_analyzer.analyze(
                context_text, preliminary_score
            )
            llm_score = llm_result.get('score', 0)
            llm_used = llm_result.get('available', False)

        # ===== RISK FUSION =====
        layer_scores = {
            'rule': rule_score,
            'ml': ml_score,
            'context': context_score,
            'behaviour': behaviour_score,
            'llm': llm_score,
        }

        final_score = self._fuse_scores(layer_scores, llm_used, weights=policy['risk_weights'])

        # Acute Threat Safety Override:
        # A direct harm threat (e.g. "i will kill you"), explicit sexual predation,
        # or direct violence in the current message represents acute life/safety danger.
        # It must NEVER be diluted or suppressed by calm historical messages.
        has_acute_danger = any(
            s.get('subcategory') in ('direct_harm', 'sexual_request', 'sexual_content', 'location_threat', 'self_injury')
            for s in rule_result.get('raw_signals', [])
            if s.get('weight', 0) >= 0.7
        )
        if has_acute_danger:
            acute_floor = max(75.0, float(rule_score) * 0.9)
            final_score = max(final_score, acute_floor)
        elif rule_score >= policy['rule_floor_min']:
            # Active risk floor: rule-identified threats/risks must not be diluted to SAFE
            rule_floor = float(rule_score) * 0.85
            if ml_confident and ml_score >= 70:
                # Strong corroboration between Layer 1 rules and Layer 2 ML on a new/short chat
                rule_floor = max(rule_floor, float(rule_score) * 0.45 + float(ml_score) * 0.55)
            if policy['sensitivity'] == 'high':
                rule_floor = max(rule_floor, float(safe_max + 1))
            final_score = max(final_score, rule_floor)
        elif policy['sensitivity'] == 'high' and (
            context_result.get('context_type') == 'suspicious'
            or ml_score >= 22
        ):
            final_score = max(final_score, float(safe_max + 1))

        severity = get_severity(int(final_score), thresholds=policy['risk_thresholds'])

        # Collect all reasons
        reasons = []
        reasons.extend(rule_result.get('signals', []))
        if ml_result.get('category', 'SAFE') != 'SAFE' and (ml_confident or rule_score > 0):
            reasons.append(
                f"ML classified as {ml_result['category']} "
                f"(confidence: {ml_result.get('confidence', 0):.0%})"
            )
        elif subtle_ml_cat:
            reasons.append(
                f"Subtle ML risk signal: {subtle_ml_cat[0]} "
                f"(probability: {subtle_ml_cat[1]:.0%})"
            )
        reasons.extend(context_result.get('signals', []))
        reasons.extend(behaviour_result.get('signals', []))
        if llm_used and llm_result.get('reason'):
            reasons.append(f"LLM: {llm_result['reason']}")
        if detected_language != 'en' and int(final_score) >= 30:
            reasons.append(f"Multilingual detection ({detected_language.upper()})")

        # Merge all categories
        all_categories = dict(merged_categories)
        if context_result.get('context_type') == 'suspicious':
            all_categories['SUSPICIOUS_CONTEXT'] = 0.5
        for cat in llm_result.get('categories', []):
            all_categories[cat] = max(all_categories.get(cat, 0), 0.5)

        # If overall severity is SAFE, guarantee clean reporting
        if severity == 'SAFE' or final_score <= safe_max:
            all_categories = {k: v for k, v in all_categories.items() if v >= 0.7}
            if not all_categories:
                all_categories = {'SAFE': 1.0}
            reasons = [r for r in reasons if not r.startswith("ML classified as")]

        # Save risk score to DB
        risk_record = {
            'risk_id': generate_uuid(),
            'conversation_id': conversation_id,
            'message_id': message.get('message_id'),
            'risk_score': int(final_score),
            'severity': severity,
            'language': detected_language,
            'categories': all_categories,
            'rule_score': rule_score,
            'ml_score': ml_score,
            'context_score': context_score,
            'behaviour_score': behaviour_score,
            'llm_score': llm_score,
            'timestamp': datetime.now(timezone.utc),
            'reasons': reasons[:10],  # Top 10 reasons
        }
        self._save_risk_score(risk_record)

        # ===== ALERT DECISION =====
        should_alert, alert_data = self._make_alert_decision(
            final_score=int(final_score),
            severity=severity,
            layer_scores=layer_scores,
            behaviour_result=behaviour_result,
            ml_result=ml_result,
            conversation_id=conversation_id,
            child_id=child_id,
            contact_id=contact_id,
            contact_name=contact_name,
            categories=all_categories,
            reasons=reasons,
            policy=policy,
        )

        return {
            'risk_score': int(final_score),
            'severity': severity,
            'language': detected_language,
            'categories': all_categories,
            'reasons': reasons[:10],
            'should_alert': should_alert,
            'layer_scores': layer_scores,
            'alert_data': alert_data,
        }

    def _fuse_scores(self, layer_scores: dict, llm_used: bool, weights: Optional[dict] = None) -> float:
        """Fuse layer scores using configured weights."""
        weights = dict(weights or getattr(settings, 'RISK_WEIGHTS', {
            'rule': 0.20, 'ml': 0.25, 'context': 0.25,
            'behaviour': 0.20, 'llm': 0.10,
        }))

        if not llm_used:
            # Redistribute LLM weight proportionally
            llm_weight = weights.pop('llm', 0.10)
            remaining_total = sum(weights.values())
            if remaining_total > 0:
                for key in weights:
                    weights[key] += llm_weight * (weights[key] / remaining_total)
        
        final_score = sum(
            layer_scores.get(layer, 0) * weight
            for layer, weight in weights.items()
        )

        return max(0, min(100, final_score))

    def _make_alert_decision(
        self,
        final_score: int,
        severity: str,
        layer_scores: dict,
        behaviour_result: dict,
        conversation_id: str,
        child_id: str,
        contact_id: str,
        contact_name: str,
        categories: dict,
        reasons: list,
        ml_result: Optional[dict] = None,
        policy: Optional[dict] = None,
    ) -> Tuple[bool, Optional[dict]]:
        policy = policy or get_monitoring_policy(self.db, child_id=child_id)
        safe_max = policy['risk_thresholds']['safe']
        alert_threshold = policy['alert_threshold']
        sensitivity = policy['sensitivity']

        # STRICT RULE: Never generate alerts when the overall severity is SAFE
        if severity == 'SAFE' or final_score <= safe_max:
            return False, None

        min_cat = 0.18 if sensitivity == 'high' else 0.25
        has_risk_category = any(
            score >= min_cat for cat, score in categories.items() if cat != 'SAFE'
        )
        ml_is_uncertain = (ml_result or {}).get('is_uncertain', False)
        corroborated = (
            layer_scores.get('rule', 0) >= 25
            or layer_scores.get('context', 0) >= 30
            or (layer_scores.get('ml', 0) >= 55 and not ml_is_uncertain)
            or behaviour_result.get('trend') == 'increasing'
        )

        should_alert = False
        if sensitivity == 'low':
            # Low (chill): only high-level risks at or above alert_threshold trigger alerts
            if final_score >= max(60, alert_threshold):
                should_alert = True
        elif sensitivity == 'high':
            # High (minute details): any risk above alert_threshold triggers an alert
            if final_score >= 60:
                should_alert = True
            elif final_score >= alert_threshold and (
                has_risk_category
                or layer_scores.get('rule', 0) >= 15
                or layer_scores.get('context', 0) >= 20
                or layer_scores.get('ml', 0) >= 22
            ):
                should_alert = True
        else:
            if final_score >= max(60, alert_threshold):
                should_alert = True
            elif final_score >= alert_threshold and has_risk_category and corroborated:
                should_alert = True

        if should_alert:
            logger.info(
                "Alert triggered for conversation %s (score=%d, severity=%s, mode=%s)",
                conversation_id, final_score, severity, sensitivity
            )

        if not should_alert:
            return False, None

        # Check cooldown
        if self._is_cooldown_active(conversation_id, cooldown_minutes=policy['alert_cooldown_minutes']):
            # Override cooldown if risk jumped significantly, severity escalated, or a new critical category appeared
            recent_alert = self._get_last_alert(conversation_id)
            if recent_alert:
                previous_score = recent_alert.get('risk_score', 0)
                score_jump = final_score - previous_score

                severity_rank = {'SAFE': 0, 'MODERATE': 1, 'HIGH': 2, 'CRITICAL': 3}
                severity_escalated = (
                    severity_rank.get(severity, 0)
                    > severity_rank.get(recent_alert.get('severity', 'SAFE'), 0)
                )

                # New critical category check (handle both list and dict stored categories)
                raw_prev_cats = recent_alert.get('categories', [])
                prev_cats = (
                    set(raw_prev_cats.keys())
                    if isinstance(raw_prev_cats, dict)
                    else set(raw_prev_cats)
                )
                curr_critical_cats = {c for c, s in categories.items() if c != 'SAFE' and s >= 0.7}
                new_critical = curr_critical_cats - prev_cats

                if severity_escalated:
                    logger.info(
                        "Overriding cooldown: severity escalated (%s -> %s)",
                        recent_alert.get('severity'), severity
                    )
                elif score_jump >= 20:
                    logger.info(
                        "Overriding cooldown: score jumped by %d points",
                        score_jump
                    )
                elif new_critical:
                    logger.info(
                        "Overriding cooldown: new critical categories: %s",
                        new_critical
                    )
                else:
                    logger.debug(
                        "Alert suppressed by cooldown for conversation %s",
                        conversation_id
                    )
                    return False, None

        # Prepare alert data
        min_alert_cat = 0.18 if sensitivity == 'high' else 0.3
        top_categories = [
            cat for cat, score in sorted(
                categories.items(), key=lambda x: x[1], reverse=True
            )
            if cat != 'SAFE' and score >= min_alert_cat
        ][:5]

        top_reasons = reasons[:5]

        alert_data = {
            'alert_id': generate_uuid(),
            'child_id': child_id,
            'conversation_id': conversation_id,
            'contact_id': contact_id,
            'contact_name': contact_name,
            'severity': severity,
            'risk_score': final_score,
            'categories': top_categories,
            'reasons': top_reasons,
            'created_at': datetime.now(timezone.utc),
            'status': 'NEW',
        }

        # Save alert to DB
        self._save_alert(alert_data)

        return True, alert_data

    def _is_cooldown_active(self, conversation_id: str, cooldown_minutes: Optional[int] = None) -> bool:
        """Check if an unresolved alert was recently sent for this conversation."""
        try:
            if self.db is None:
                return False
            if cooldown_minutes is None:
                cooldown_minutes = getattr(
                    settings, 'ALERT_COOLDOWN_MINUTES', 30
                )
            if cooldown_minutes <= 0:
                return False
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)
            recent = self.db.alerts.find_one({
                'conversation_id': conversation_id,
                'created_at': {'$gte': cutoff},
                'status': {'$ne': 'RESOLVED'},
            })
            return recent is not None
        except Exception as e:
            logger.error("Cooldown check failed: %s", str(e))
            return False

    def _get_last_alert(self, conversation_id: str) -> Optional[dict]:
        """Get the most recent alert for a conversation."""
        try:
            if self.db is None:
                return None
            return self.db.alerts.find_one(
                {'conversation_id': conversation_id},
                sort=[('created_at', -1)],
            )
        except Exception:
            return None

    def _get_conversation_history(self, conversation_id: str, exclude_message_id: Optional[str] = None) -> list:
        """Fetch last 20 prior messages for the conversation from DB."""
        try:
            if self.db is None:
                return []
            query = {'conversation_id': conversation_id}
            if exclude_message_id:
                query['message_id'] = {'$ne': exclude_message_id}
            messages = list(
                self.db.messages.find(
                    query,
                    {'_id': 0, 'message_id': 1, 'sender_id': 1, 'receiver_id': 1,
                     'content': 1, 'timestamp': 1},
                )
                .sort('timestamp', -1)
                .limit(20)
            )
            messages.reverse()  # Chronological order
            return messages
        except Exception as e:
            logger.error(
                "Failed to fetch conversation history: %s", str(e)
            )
            return []

    def _get_participants(self, conversation_id: str) -> dict:
        """Get participant info and identify child vs contact."""
        result = {'child_id': None, 'contact_id': None, 'contact_name': 'Unknown'}
        try:
            if self.db is None:
                return result

            conversation = self.db.conversations.find_one(
                {'conversation_id': conversation_id}
            )
            if not conversation:
                return result

            participant_ids = conversation.get('participants', [])

            for pid in participant_ids:
                user = self.db.users.find_one({'_id': pid})
                if not user:
                    continue
                role = user.get('role', '')
                if role == 'CHILD':
                    result['child_id'] = pid
                elif role == 'CONTACT':
                    result['contact_id'] = pid
                    result['contact_name'] = user.get('name', 'Unknown')

            # If roles aren't set, use first two participants
            if not result['child_id'] and len(participant_ids) >= 1:
                result['child_id'] = participant_ids[0]
            if not result['contact_id'] and len(participant_ids) >= 2:
                result['contact_id'] = participant_ids[1]

        except Exception as e:
            logger.error("Failed to get participants: %s", str(e))

        return result

    def _save_risk_score(self, risk_record: dict):
        """Save risk score record to database."""
        try:
            if self.db is not None:
                self.db.risk_scores.insert_one(risk_record)
                from backend.database.mongodb import save_mock_db
                save_mock_db()
        except Exception as e:
            logger.error("Failed to save risk score: %s", str(e))

    def _save_alert(self, alert_data: dict):
        """Save alert to database."""
        try:
            if self.db is not None:
                self.db.alerts.insert_one(alert_data)
                from backend.database.mongodb import save_mock_db
                save_mock_db()
                logger.info(
                    "Alert saved: %s (severity=%s, score=%d)",
                    alert_data['alert_id'],
                    alert_data['severity'],
                    alert_data['risk_score'],
                )
        except Exception as e:
            logger.error("Failed to save alert: %s", str(e))

    def _empty_result(self) -> dict:
        """Return empty/safe result for empty messages."""
        return {
            'risk_score': 0,
            'severity': 'SAFE',
            'categories': {},
            'reasons': [],
            'should_alert': False,
            'layer_scores': {
                'rule': 0, 'ml': 0, 'context': 0,
                'behaviour': 0, 'llm': 0,
            },
            'alert_data': None,
        }
