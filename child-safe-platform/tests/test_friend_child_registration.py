import pytest
import mongomock
from fastapi import HTTPException

import backend.database.mongodb as mdb
from backend.auth.routes import list_children, register
from backend.conversations.service import get_user_conversations
from backend.database.models import UserCreate, UserRole
from backend.users.service import get_user_contacts
from scripts.seed_data import seed


def _run_coro(coro):
    """Drive an async FastAPI route handler that performs no blocking awaits."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Unexpected suspension in synchronous route test")


class TestFriendChildRegistration:
    """Verifies friend registration links exclusively to the selected child."""

    @pytest.fixture
    def seeded_db(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        seed()
        return db

    def test_list_children_for_registration(self, seeded_db):
        res = _run_coro(list_children())
        children = res['children']
        names = {c['name'] for c in children}
        assert 'Nimai' in names
        assert 'Diya' in names
        for c in children:
            assert set(c.keys()) == {'_id', 'name'}

    def test_friend_registered_for_selected_child_only(self, seeded_db):
        payload = UserCreate(
            name='Riya',
            email='riya@example.com',
            password='password123',
            role=UserRole.CONTACT,
            child_id='CHILD002',
        )
        res = _run_coro(register(payload))
        friend = res['user']
        friend_id = friend['_id']

        # Diya (CHILD002) sees Riya in conversations and contacts
        diya_convs = get_user_conversations('CHILD002', 'CHILD')
        diya_contact_ids = {c.get('contact_id') for c in diya_convs}
        assert friend_id in diya_contact_ids

        diya_contacts = get_user_contacts('CHILD002', 'CHILD')
        assert friend_id in {c['_id'] for c in diya_contacts}

        # Nimai (CHILD001) does NOT see Riya in conversations or contacts
        nimai_convs = get_user_conversations('CHILD001', 'CHILD')
        nimai_contact_ids = {c.get('contact_id') for c in nimai_convs}
        assert friend_id not in nimai_contact_ids

        nimai_contacts = get_user_contacts('CHILD001', 'CHILD')
        assert friend_id not in {c['_id'] for c in nimai_contacts}

        # Diya still does not get Nimai-only seeded contacts (Bob, Charlie)
        assert 'BOB001' not in diya_contact_ids
        assert 'CHARLIE001' not in diya_contact_ids

        # Friend Riya sees only Diya, not Nimai
        riya_convs = get_user_conversations(friend_id, 'CONTACT')
        assert [c.get('contact_id') for c in riya_convs] == ['CHILD002']

        riya_contacts = get_user_contacts(friend_id, 'CONTACT')
        assert [c['_id'] for c in riya_contacts] == ['CHILD002']

    def test_invalid_child_id_rejected(self, seeded_db):
        payload = UserCreate(
            name='InvalidFriend',
            email='invalid@example.com',
            password='password123',
            role=UserRole.CONTACT,
            child_id='NONEXISTENT',
        )
        with pytest.raises(HTTPException) as exc_info:
            _run_coro(register(payload))
        assert exc_info.value.status_code == 400
        assert 'Selected child account not found' in exc_info.value.detail

    def test_missing_child_id_rejected_when_multiple_children_exist(self, seeded_db):
        payload = UserCreate(
            name='NoChildSelected',
            email='nochild@example.com',
            password='password123',
            role=UserRole.CONTACT,
        )
        with pytest.raises(HTTPException) as exc_info:
            _run_coro(register(payload))
        assert exc_info.value.status_code == 400
