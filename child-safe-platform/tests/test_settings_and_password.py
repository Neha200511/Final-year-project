from datetime import datetime, timezone
import mongomock
import pytest
from fastapi import HTTPException

import backend.database.mongodb as mdb
import backend.config.settings as settings_mod
import backend.alerts.routes as alerts_routes
from backend.alerts.routes import get_parent_settings, update_parent_settings
from backend.auth.routes import change_password
from backend.auth.service import authenticate_user
from backend.database.models import ChangePasswordRequest
from backend.monitoring.risk_engine import RiskEngine
from scripts.seed_data import seed


def _run_coro(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Unexpected suspension in synchronous route/engine test")


class TestSettingsAndPasswordPersistence:
    """Verifies password change and parent settings persistence and enforcement."""

    @pytest.fixture
    def seeded_db(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        seed()
        return db

    def test_change_password_persists_and_rejects_wrong_current(self, seeded_db):
        child_user = {
            '_id': 'CHILD001',
            'role': 'CHILD',
            'email': 'child@example.com',
            'name': 'Nimai',
        }

        # Wrong current password rejected
        with pytest.raises(HTTPException) as exc_info:
            _run_coro(
                change_password(
                    ChangePasswordRequest(current_password='wrongpass', new_password='newpass123'),
                    current_user=child_user,
                )
            )
        assert exc_info.value.status_code == 400
        assert 'Current password is incorrect' in exc_info.value.detail

        # Valid change persists in DB and updates login authentication
        res = _run_coro(
            change_password(
                ChangePasswordRequest(current_password='demo123', new_password='newpass123'),
                current_user=child_user,
            )
        )
        assert res['success'] is True
        assert authenticate_user('child@example.com', 'demo123') is None
        assert authenticate_user('child@example.com', 'newpass123') is not None

    def test_parent_settings_save_load_and_affect_alert_threshold(self, seeded_db, monkeypatch, tmp_path):
        isolated_settings_file = tmp_path / 'monitoring_settings.json'
        isolated_db_file = str(tmp_path / 'db_storage.pkl')
        monkeypatch.setattr(settings_mod, 'SETTINGS_FILE', isolated_settings_file)
        monkeypatch.setattr(alerts_routes, 'SETTINGS_FILE', isolated_settings_file)
        monkeypatch.setattr(mdb, 'PERSIST_FILE', isolated_db_file)

        # Reset live settings singleton to clean moderate defaults without touching real disk files
        settings_mod.apply_sensitivity_to_settings(
            sensitivity='moderate',
            realtime_alerts=True,
            alert_cooldown_minutes=30,
            persist_file=False,
        )

        parent_user = {
            '_id': 'PARENT001',
            'role': 'PARENT',
            'email': 'parent@example.com',
            'name': 'Parent User',
        }

        try:
            # Defaults before saving
            defaults = _run_coro(get_parent_settings(current_user=parent_user))
            assert defaults['sensitivity'] == 'moderate'
            assert defaults['alert_threshold'] == 35
            assert defaults['realtime_alerts'] is True
            assert defaults['alert_cooldown_minutes'] == 30
            assert set(defaults['presets'].keys()) == {'low', 'moderate', 'high'}

            # Save custom settings using merged dict payload API
            saved = _run_coro(
                update_parent_settings(
                    {
                        'sensitivity': 'low',
                        'alert_threshold': 80,
                        'realtime_alerts': False,
                        'alert_cooldown_minutes': 45,
                    },
                    current_user=parent_user,
                )
            )
            assert saved['sensitivity'] == 'low'
            assert saved['alert_threshold'] == 80
            assert saved['realtime_alerts'] is False
            assert saved['alert_cooldown_minutes'] == 45
            assert isolated_settings_file.exists()

            # Reload confirms DB + settings persistence
            loaded = _run_coro(get_parent_settings(current_user=parent_user))
            assert loaded['sensitivity'] == 'low'
            assert loaded['alert_threshold'] == 80
            assert loaded['realtime_alerts'] is False
            assert loaded['alert_cooldown_minutes'] == 45

            # Saved alert_threshold=80 prevents moderate-level alert under threshold
            engine = RiskEngine(seeded_db)
            msg = {
                'message_id': 'M_SET_1',
                'conversation_id': 'CHAT005',
                'sender_id': 'ALICE001',
                'receiver_id': 'CHILD002',
                'content': "Don't tell your parents about this",
                'timestamp': datetime.now(timezone.utc),
            }
            analysis = _run_coro(engine.analyze_message(msg, 'CHAT005'))
            assert analysis['risk_score'] < 80
            assert analysis['should_alert'] is False
        finally:
            monkeypatch.undo()
            settings_mod.load_persisted_settings()
