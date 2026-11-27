from backend.database.mongodb import get_database
from backend.utils.helpers import format_user

def get_user_contacts(user_id: str, user_role: str) -> list:
    db = get_database()
    target_role = 'CONTACT' if user_role == 'CHILD' else ('CHILD' if user_role == 'CONTACT' else None)
    if not target_role:
        return []

    convs = list(db.conversations.find({'participants': user_id}))
    peer_ids = []
    seen = set()
    for conv in convs:
        for pid in conv.get('participants', []):
            if pid != user_id and pid not in seen:
                seen.add(pid)
                peer_ids.append(pid)

    if not peer_ids:
        return []

    peer_users = list(db.users.find({'_id': {'$in': peer_ids}, 'role': target_role}))
    return [format_user(u) for u in peer_users]

def get_user_profile(user_id: str) -> dict:
    db = get_database()
    user = db.users.find_one({'_id': user_id})
    return format_user(user)
