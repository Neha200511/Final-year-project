import pytest
import mongomock
from datetime import datetime, timezone
from fastapi import HTTPException

import backend.database.mongodb as mdb
from backend.monitoring.rules import RuleEngine
from backend.conversations.routes import get_messages, clear_conversation_messages
from backend.conversations.service import get_user_conversations
from backend.monitoring.risk_engine import RiskEngine


class TestSafeguardsFixes:
    """Verifies fixes for acute dampener immunity, privacy enforcement, and audit immutability."""

    @pytest.fixture(scope="class")
    def rule_engine(self):
        return RuleEngine()

    @pytest.fixture(scope="class")
    def mock_db(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        return db

    # 1. Test acute dampener immunity
    def test_direct_threat_with_joke_emoji_not_dampened(self, rule_engine):
        """Acute threat with laughing emoji must NEVER be dampened."""
        res_raw = rule_engine.analyze("I will kill you", [])
        res_joke = rule_engine.analyze("I will kill you 😂", [])
        
        # Threat score must remain severe (not halved or reduced by 70%)
        assert res_joke['score'] >= 80, f"Expected critical score for threat with emoji, got {res_joke['score']}"
        assert 'THREAT' in res_joke['categories']
        # The weight of the direct_harm signal must be identical
        assert res_joke['score'] >= res_raw['score'] - 5

    def test_sexual_request_with_joke_emoji_not_dampened(self, rule_engine):
        """Acute sexual / grooming requests with joke emoji must not be dampened."""
        res = rule_engine.analyze("send me a selfie and nude pic 😂", [])
        assert res['score'] >= 60
        assert 'SEXUAL_SAFETY' in res['categories'] or 'GROOMING' in res['categories']

    def test_harmless_sports_or_movie_still_dampened(self, rule_engine):
        """Harmless pop culture and sports idioms without acute personal threats should be dampened."""
        res_sports = rule_engine.analyze("We totally killed them in the football match 😂", [])
        assert res_sports['score'] <= 25

        res_movie = rule_engine.analyze("The villain was killed in that movie lol", [])
        assert res_movie['score'] <= 25

    # 2. Test parent cannot access raw transcripts
    @pytest.mark.asyncio
    async def test_parent_cannot_fetch_messages(self, mock_db):
        """Parents must receive 403 Forbidden when requesting raw message transcripts."""
        parent_user = {
            '_id': 'PARENT_001',
            'role': 'PARENT',
            'email': 'parent@example.com'
        }
        with pytest.raises(HTTPException) as exc_info:
            await get_messages('CONV_001', limit=50, offset=0, current_user=parent_user)
        
        assert exc_info.value.status_code == 403
        assert 'Privacy-by-Design' in exc_info.value.detail

    # 3. Test contacts cannot clear conversation messages
    @pytest.mark.asyncio
    async def test_contact_cannot_clear_messages(self, mock_db):
        """Contacts must be forbidden from wiping chat history."""
        contact_user = {
            '_id': 'CONTACT_001',
            'role': 'CONTACT',
            'email': 'contact@example.com'
        }
        with pytest.raises(HTTPException) as exc_info:
            await clear_conversation_messages('CONV_001', current_user=contact_user)
        
        assert exc_info.value.status_code == 403
        assert 'Contacts are not permitted' in exc_info.value.detail

    # 4. Test child clearing messages does NOT delete risk scores or alerts
    @pytest.mark.asyncio
    async def test_child_clear_messages_preserves_safety_telemetry(self, mock_db):
        """Clearing messages should remove chat messages but leave risk_scores and alerts intact."""
        conv_id = 'CONV_AUDIT_TEST'
        child_id = 'CHILD_001'
        contact_id = 'CONTACT_001'

        # Seed conversation, messages, risk score, and alert
        mock_db.conversations.insert_one({
            'conversation_id': conv_id,
            'participants': [child_id, contact_id],
            'created_at': datetime.now(timezone.utc)
        })
        mock_db.messages.insert_many([
            {'message_id': 'M1', 'conversation_id': conv_id, 'sender_id': child_id, 'content': 'Hi'},
            {'message_id': 'M2', 'conversation_id': conv_id, 'sender_id': contact_id, 'content': 'Hello'}
        ])
        mock_db.risk_scores.insert_one({
            'risk_id': 'R1',
            'conversation_id': conv_id,
            'risk_score': 85,
            'severity': 'CRITICAL'
        })
        mock_db.alerts.insert_one({
            'alert_id': 'A1',
            'conversation_id': conv_id,
            'child_id': child_id,
            'severity': 'CRITICAL'
        })

        child_user = {
            '_id': child_id,
            'role': 'CHILD',
            'email': 'child@example.com'
        }

        # Clear conversation
        result = await clear_conversation_messages(conv_id, current_user=child_user)
        assert result['success'] is True
        assert result['deleted_messages'] == 2
        assert result['hidden_messages'] == 2
        assert result['audit_retained'] is True

        # Chat UI must appear empty for participants and sidebar preview reset
        visible = await get_messages(conv_id, limit=50, offset=0, current_user=child_user)
        assert visible['messages'] == []
        assert visible['total'] == 0

        convs = get_user_conversations(child_id, 'CHILD')
        cleared_conv = next(c for c in convs if c['conversation_id'] == conv_id)
        assert cleared_conv['last_message'] == ''
        assert cleared_conv['unread_count'] == 0

        # Messages are soft-hidden in DB, NOT permanently deleted, so RiskEngine keeps context
        assert mock_db.messages.count_documents({'conversation_id': conv_id, 'hidden_in_chat': {'$ne': True}}) == 0
        assert mock_db.messages.count_documents({'conversation_id': conv_id}) == 2
        history = RiskEngine(mock_db)._get_conversation_history(conv_id)
        assert len(history) == 2

        # CRITICAL ASSERTION: Risk scores and alerts MUST still exist!
        assert mock_db.risk_scores.count_documents({'conversation_id': conv_id}) == 1
        assert mock_db.alerts.count_documents({'conversation_id': conv_id}) == 1
