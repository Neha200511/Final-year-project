from fastapi import APIRouter, Depends, HTTPException, status
from backend.auth.security import get_current_user
from backend.conversations.service import (
    create_conversation, get_user_conversations, 
    get_conversation, verify_participant
)
from backend.database.models import ConversationCreate
from backend.database.mongodb import get_database
from backend.utils.helpers import format_timestamp

router = APIRouter(prefix='/api', tags=['Conversations'])

@router.post('/conversations')
async def create_conv(data: ConversationCreate, current_user: dict = Depends(get_current_user)):
    conv = create_conversation(current_user['_id'], data.participant_id)
    return {'conversation': conv}

@router.get('/conversations')
async def get_conversations(current_user: dict = Depends(get_current_user)):
    conversations = get_user_conversations(current_user['_id'], current_user['role'])
    return {'conversations': conversations}

@router.get('/conversations/{conversation_id}')
async def get_conv(conversation_id: str, current_user: dict = Depends(get_current_user)):
    if not verify_participant(conversation_id, current_user['_id']):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Access denied')
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail='Conversation not found')
    db = get_database()
    other_id = [p for p in conv.get('participants', []) if p != current_user['_id']]
    if other_id:
        other_user = db.users.find_one({'_id': other_id[0]})
        if other_user:
            conv['contact_name'] = other_user.get('name', 'Unknown')
            conv['contact_id'] = other_user['_id']
            conv['contact_status'] = other_user.get('status', 'offline')
    return {'conversation': conv}

@router.get('/messages/{conversation_id}')
async def get_messages(conversation_id: str, limit: int = 50, offset: int = 0, current_user: dict = Depends(get_current_user)):
    # Privacy-by-Design enforcement: PARENT accounts cannot view raw chat transcripts
    if current_user['role'] == 'PARENT':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Access denied. In accordance with Privacy-by-Design safeguards, parents cannot access raw message transcripts.'
        )

    if not verify_participant(conversation_id, current_user['_id']):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Access denied')
    
    db = get_database()
    visible_query = {'conversation_id': conversation_id, 'hidden_in_chat': {'$ne': True}}
    messages = list(
        db.messages.find(visible_query)
        .sort('timestamp', 1)
        .skip(offset)
        .limit(limit)
    )
    result = []
    for msg in messages:
        result.append({
            'message_id': msg.get('message_id', ''),
            'conversation_id': msg.get('conversation_id', ''),
            'sender_id': msg.get('sender_id', ''),
            'receiver_id': msg.get('receiver_id', ''),
            'content': msg.get('content', ''),
            'timestamp': format_timestamp(msg.get('timestamp')),
            'message_type': msg.get('message_type', 'text'),
            'delivery_status': msg.get('delivery_status', 'sent')
        })
    total = db.messages.count_documents(visible_query)
    return {'messages': result, 'total': total}

@router.delete('/conversations/{conversation_id}/messages')
async def clear_conversation_messages(conversation_id: str, current_user: dict = Depends(get_current_user)):
    """Hide chat messages from UI for a fresh start while preserving history, risk logs, and alerts."""
    # Restrict: external contacts cannot wipe child chat history
    if current_user['role'] == 'CONTACT':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Contacts are not permitted to clear conversation history.'
        )

    if not verify_participant(conversation_id, current_user['_id']):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Access denied')
    
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail='Conversation not found')
    
    db = get_database()
    
    # Soft-hide messages from chat UI so RiskEngine/ContextAnalyzer still retain full history
    from datetime import datetime
    now = datetime.utcnow()
    hidden = db.messages.update_many(
        {'conversation_id': conversation_id, 'hidden_in_chat': {'$ne': True}},
        {'$set': {'hidden_in_chat': True, 'cleared_at': now, 'cleared_by': current_user['_id']}}
    )
    
    # CRITICAL SAFEGUARD: Do NOT delete messages, risk_scores, or alerts.
    # Conversation context, safety telemetry, and parental notifications remain intact.
    
    # Reset conversation timestamps
    db.conversations.update_one(
        {'conversation_id': conversation_id},
        {'$set': {'last_message_at': now, 'updated_at': now}}
    )

    from backend.auth.service import create_audit_log
    create_audit_log(
        current_user['_id'],
        'CONVERSATION_CLEARED',
        f'Messages hidden from chat UI for conversation {conversation_id} (hid {hidden.modified_count} messages; context & safety telemetry preserved)'
    )
    
    from backend.database.mongodb import save_mock_db
    save_mock_db()
    
    return {
        'success': True,
        'deleted_messages': hidden.modified_count,
        'hidden_messages': hidden.modified_count,
        'conversation_id': conversation_id,
        'audit_retained': True
    }
