import pytest
from datetime import datetime, timezone
import mongomock

import backend.database.mongodb as mdb
from backend.alerts.routes import (
    get_parent_children, link_child_to_parent,
    parent_overview, parent_conversations, parent_alerts, get_reports
)
from scripts.seed_data import seed


class TestMultiChildAccounts:
    """Verifies backend multi-child support, isolation, and toggling."""

    @pytest.fixture(scope="class")
    def seeded_db(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        seed()
        return db

    @pytest.fixture
    def parent_user(self):
        return {
            '_id': 'PARENT001',
            'role': 'PARENT',
            'email': 'parent@example.com',
            'name': 'Parent User'
        }

    # 1. Test listing all linked children
    @pytest.mark.asyncio
    async def test_get_parent_children_list(self, seeded_db, parent_user):
        """Parent should receive both Child A (Nimai) and Child B (Diya)."""
        res = await get_parent_children(current_user=parent_user)
        assert 'children' in res
        children = res['children']
        assert len(children) >= 2

        child_names = [c['name'] for c in children]
        assert 'Nimai' in child_names
        assert 'Diya' in child_names

    # 2. Test toggling between Child A and Child B overview
    @pytest.mark.asyncio
    async def test_parent_overview_toggling(self, seeded_db, parent_user):
        """Child A (Nimai) has risk alert, Child B (Diya) is completely safe."""
        overview_a = await parent_overview(child_id='CHILD001', current_user=parent_user)
        overview_b = await parent_overview(child_id='CHILD002', current_user=parent_user)

        # Child A has high risk contact (Charlie) and open alerts
        assert overview_a['child_id'] == 'CHILD001'
        assert overview_a['child_name'] == 'Nimai'
        assert overview_a['active_conversations'] == 4
        assert overview_a['open_alerts'] >= 1
        assert overview_a['overall_risk_score'] > 20

        # Child B has safe discussions (Alice & David) and 0 open alerts
        assert overview_b['child_id'] == 'CHILD002'
        assert overview_b['child_name'] == 'Diya'
        assert overview_b['active_conversations'] == 2
        assert overview_b['open_alerts'] == 0
        assert overview_b['safety_status'] == 'SAFE'
        assert overview_b['overall_risk_score'] <= 15

    # 3. Test conversation channel isolation per child
    @pytest.mark.asyncio
    async def test_parent_conversations_isolation(self, seeded_db, parent_user):
        """Each child's conversation list is strictly isolated."""
        convs_a = await parent_conversations(child_id='CHILD001', current_user=parent_user)
        convs_b = await parent_conversations(child_id='CHILD002', current_user=parent_user)

        conv_ids_a = {c['conversation_id'] for c in convs_a['conversations']}
        conv_ids_b = {c['conversation_id'] for c in convs_b['conversations']}

        # Child A channels: CHAT001-CHAT004
        assert 'CHAT001' in conv_ids_a
        assert 'CHAT003' in conv_ids_a  # Charlie

        # Child B channels: CHAT005-CHAT006
        assert 'CHAT005' in conv_ids_b
        assert 'CHAT006' in conv_ids_b

        # No channel overlap between children
        assert conv_ids_a.isdisjoint(conv_ids_b)

    # 4. Test alerts filtered by child
    @pytest.mark.asyncio
    async def test_parent_alerts_filtered(self, seeded_db, parent_user):
        """Alerts should correspond to the selected child."""
        alerts_a = await parent_alerts(child_id='CHILD001', current_user=parent_user)
        alerts_b = await parent_alerts(child_id='CHILD002', current_user=parent_user)

        # Child A has Charlie's grooming alert
        assert len(alerts_a['alerts']) >= 1
        assert any(a['contact_name'] == 'Charlie' for a in alerts_a['alerts'])

        # Child B has 0 alerts
        assert len(alerts_b['alerts']) == 0

    # 5. Test dynamically linking another child account
    @pytest.mark.asyncio
    async def test_link_new_child_dynamically(self, seeded_db, parent_user):
        """Parents can dynamically link a new registered child account."""
        # Create third child
        seeded_db.users.insert_one({
            '_id': 'CHILD003',
            'name': 'Rohan',
            'email': 'rohan@example.com',
            'role': 'CHILD',
            'status': 'offline'
        })

        link_res = await link_child_to_parent(
            payload={'email': 'rohan@example.com'},
            current_user=parent_user
        )
        assert link_res['success'] is True
        assert link_res['child']['name'] == 'Rohan'

        # Verify Rohan is now in the children list
        children_res = await get_parent_children(current_user=parent_user)
        child_ids = [c['_id'] for c in children_res['children']]
        assert 'CHILD003' in child_ids
