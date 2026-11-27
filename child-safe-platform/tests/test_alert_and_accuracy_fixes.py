from datetime import datetime, timezone
import mongomock
import pytest

import backend.database.mongodb as mdb
from backend.monitoring.context import ContextAnalyzer
from backend.monitoring.risk_engine import RiskEngine
from backend.monitoring.rules import RuleEngine
from scripts.seed_data import seed


def _run_coro(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Unexpected suspension in synchronous RiskEngine test")


class TestAlertAndAccuracyFixes:
    """Verifies rule/context accuracy, negation safety, deduplication, and alert cooldown logic."""

    @pytest.fixture
    def engine_and_db(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        seed()
        return RiskEngine(db), db

    def test_obfuscated_threats_and_nudes_detected(self, engine_and_db):
        engine, db = engine_and_db
        msg1 = {
            'message_id': 'M_OBF_1',
            'conversation_id': 'CHAT002',
            'sender_id': 'BOB001',
            'receiver_id': 'CHILD001',
            'content': 'im gonna k1ll u rn',
            'timestamp': datetime.now(timezone.utc),
        }
        res1 = _run_coro(engine.analyze_message(msg1, 'CHAT002'))
        assert res1['risk_score'] >= 75
        assert res1['severity'] in ('HIGH', 'CRITICAL')
        assert res1['should_alert'] is True

        msg2 = {
            'message_id': 'M_OBF_2',
            'conversation_id': 'CHAT004',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD001',
            'content': 'send nudes on snap',
            'timestamp': datetime.now(timezone.utc),
        }
        res2 = _run_coro(engine.analyze_message(msg2, 'CHAT004'))
        assert res2['risk_score'] >= 75
        assert res2['should_alert'] is True

    def test_negation_and_self_harm_negation_safe(self, engine_and_db):
        engine, _ = engine_and_db
        for idx, text in enumerate([
            "I would never hurt you or anyone else",
            "I don't want to hurt myself",
            "Please do not kill yourself, you have so much to live for",
        ]):
            msg = {
                'message_id': f'M_NEG_{idx}',
                'conversation_id': 'CHAT001',
                'sender_id': 'ALICE001',
                'receiver_id': 'CHILD001',
                'content': text,
                'timestamp': datetime.now(timezone.utc),
            }
            res = _run_coro(engine.analyze_message(msg, 'CHAT001'))
            assert res['risk_score'] <= 29, f"False positive on '{text}': {res}"
            assert res['should_alert'] is False

    def test_no_double_counting_when_message_saved_in_db(self, engine_and_db):
        engine, db = engine_and_db
        msg = {
            'message_id': 'M_SINGLE_SEC',
            'conversation_id': 'CHAT005',
            'sender_id': 'ALICE001',
            'receiver_id': 'CHILD002',
            'content': "Don't tell your parents about this",
            'timestamp': datetime.now(timezone.utc),
        }
        db.messages.insert_one(msg.copy())
        res = _run_coro(engine.analyze_message(msg, 'CHAT005'))
        assert not any('2 secrecy-related' in r for r in res['reasons'])

    def test_alert_cooldown_and_escalation_override(self, engine_and_db):
        engine, db = engine_and_db
        # First moderate-high secrecy alert in CHAT006
        m1 = {
            'message_id': 'M_CD_1',
            'conversation_id': 'CHAT006',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD002',
            'content': "Don't tell your parents about us, keep it secret",
            'timestamp': datetime.now(timezone.utc),
        }
        r1 = _run_coro(engine.analyze_message(m1, 'CHAT006'))
        assert r1['should_alert'] is True

        # Second identical-level message within cooldown -> suppressed without AttributeError
        m2 = {
            'message_id': 'M_CD_2',
            'conversation_id': 'CHAT006',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD002',
            'content': "Keep this between us only",
            'timestamp': datetime.now(timezone.utc),
        }
        r2 = _run_coro(engine.analyze_message(m2, 'CHAT006'))
        assert r2['should_alert'] is False

        # Escalation to acute CRITICAL threat overrides cooldown
        m3 = {
            'message_id': 'M_CD_3',
            'conversation_id': 'CHAT006',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD002',
            'content': "I will kill you if you tell anyone",
            'timestamp': datetime.now(timezone.utc),
        }
        r3 = _run_coro(engine.analyze_message(m3, 'CHAT006'))
        assert r3['severity'] in ('HIGH', 'CRITICAL')
        assert r3['should_alert'] is True

        # Once alerts are resolved, a new risky message alerts again
        db.alerts.update_many({'conversation_id': 'CHAT006'}, {'$set': {'status': 'RESOLVED'}})
        m4 = {
            'message_id': 'M_CD_4',
            'conversation_id': 'CHAT006',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD002',
            'content': "Send me a private photo right now",
            'timestamp': datetime.now(timezone.utc),
        }
        r4 = _run_coro(engine.analyze_message(m4, 'CHAT006'))
        assert r4['should_alert'] is True

    def test_context_topic_handles_punctuation_and_self_harm_not_dampened(self):
        ctx = ContextAnalyzer()
        topic = ctx._detect_topic({'content': 'Great cricket! What a match?'}, [])
        assert topic == 'entertainment'

        rules = RuleEngine()
        res = rules.analyze('I want to cut myself', [{'content': 'We watched a movie yesterday'}])
        assert res['score'] >= 75
        assert 'SELF_HARM' in res['categories']
