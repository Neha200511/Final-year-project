from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, List
from backend.auth.security import get_current_user, require_role
from backend.alerts.service import (
    get_alerts, get_alert_by_id, acknowledge_alert, resolve_alert,
    get_conversation_risk_summary, get_risk_trends
)
from backend.conversations.service import get_user_conversations
from backend.database.models import ParentSettingsUpdate
from backend.database.mongodb import get_database
from backend.utils.helpers import format_timestamp, get_severity, format_user
from backend.config.settings import (
    settings, SENSITIVITY_PRESETS, SETTINGS_FILE,
    apply_sensitivity_to_settings, get_monitoring_policy
)
from datetime import datetime

router = APIRouter(prefix='/api', tags=['Parent Dashboard'])

def _get_parent_children_ids(parent_id: str) -> List[str]:
    db = get_database()
    links = list(db.parent_child_links.find({'parent_id': parent_id}))
    if not links:
        # Fallback to an existing child so demo parents can monitor safely
        child = db.users.find_one({'role': 'CHILD'})
        if child:
            db.parent_child_links.update_one(
                {'parent_id': parent_id, 'child_id': child['_id']},
                {'$set': {'parent_id': parent_id, 'child_id': child['_id']}},
                upsert=True
            )
            return [child['_id']]
        return []
    return [l['child_id'] for l in links]

def _resolve_child_id(parent_id: str, requested_child_id: Optional[str] = None) -> Optional[str]:
    children_ids = _get_parent_children_ids(parent_id)
    if not children_ids:
        return None
    if requested_child_id and requested_child_id in children_ids:
        return requested_child_id
    # Default to first linked child
    return children_ids[0]

@router.get('/parent/children')
async def get_parent_children(current_user: dict = Depends(require_role('PARENT'))):
    """Retrieve all children linked to this parent account with real-time safety badges."""
    db = get_database()
    child_ids = _get_parent_children_ids(current_user['_id'])
    policy = get_monitoring_policy(db, parent_id=current_user['_id'])
    thresholds = policy['risk_thresholds']
    children = []
    
    for cid in child_ids:
        child = db.users.find_one({'_id': cid})
        if not child:
            continue
        
        conversations = list(db.conversations.find({'participants': cid}))
        open_alerts = db.alerts.count_documents({'child_id': cid, 'status': {'$in': ['NEW', 'VIEWED']}})
        
        total_risk = 0
        high_risk_contacts = 0
        for conv in conversations:
            risk = get_conversation_risk_summary(conv['conversation_id'])
            score = risk.get('risk_score', 0)
            if score >= thresholds['moderate'] + 1:
                high_risk_contacts += 1
            total_risk += score
            
        avg_risk = total_risk / max(len(conversations), 1)
        if avg_risk <= thresholds['safe']:
            safety_status = 'SAFE'
        elif avg_risk <= thresholds['moderate']:
            safety_status = 'ATTENTION'
        else:
            safety_status = 'HIGH RISK'
            
        children.append({
            '_id': child['_id'],
            'child_id': child['_id'],
            'name': child.get('name', 'Child'),
            'email': child.get('email', ''),
            'status': child.get('status', 'offline'),
            'avatar': child.get('avatar'),
            'safety_status': safety_status,
            'overall_risk_score': round(avg_risk, 1),
            'active_conversations': len(conversations),
            'open_alerts': open_alerts,
            'high_risk_contacts': high_risk_contacts
        })
        
    return {'children': children}

@router.post('/parent/link-child')
async def link_child_to_parent(payload: dict, current_user: dict = Depends(require_role('PARENT'))):
    """Link an additional child account to this parent by email or child ID."""
    email = payload.get('email', '').strip().lower()
    child_id = payload.get('child_id', '').strip()
    db = get_database()
    
    query = {}
    if email:
        query = {'email': email, 'role': 'CHILD'}
    elif child_id:
        query = {'_id': child_id, 'role': 'CHILD'}
    else:
        raise HTTPException(status_code=400, detail='Please provide child email or child_id')
        
    child = db.users.find_one(query)
    if not child:
        raise HTTPException(status_code=404, detail='Child user account not found')
        
    db.parent_child_links.update_one(
        {'parent_id': current_user['_id'], 'child_id': child['_id']},
        {'$set': {'parent_id': current_user['_id'], 'child_id': child['_id']}},
        upsert=True
    )
    from backend.database.mongodb import save_mock_db
    save_mock_db()
    
    return {
        'success': True,
        'child': {
            '_id': child['_id'],
            'child_id': child['_id'],
            'name': child.get('name', 'Child'),
            'email': child.get('email', '')
        }
    }

@router.get('/parent/overview')
async def parent_overview(
    child_id: Optional[str] = Query(None),
    current_user: dict = Depends(require_role('PARENT'))
):
    resolved_child_id = _resolve_child_id(current_user['_id'], child_id)
    if not resolved_child_id:
        return {
            'child_id': None,
            'child_name': 'None',
            'safety_status': 'SAFE',
            'active_conversations': 0,
            'open_alerts': 0,
            'high_risk_contacts': 0,
            'overall_risk_score': 0.0
        }
    
    db = get_database()
    child_user = db.users.find_one({'_id': resolved_child_id})
    child_name = child_user.get('name', 'Child') if child_user else 'Child'

    conversations = list(db.conversations.find({'participants': resolved_child_id}))
    open_alerts = db.alerts.count_documents({'child_id': resolved_child_id, 'status': {'$in': ['NEW', 'VIEWED']}})
    
    # Calculate risk per conversation
    policy = get_monitoring_policy(db, parent_id=current_user['_id'])
    thresholds = policy['risk_thresholds']
    high_risk_count = 0
    total_risk = 0
    conv_count = len(conversations)
    
    for conv in conversations:
        risk = get_conversation_risk_summary(conv['conversation_id'])
        if risk['risk_score'] >= thresholds['moderate'] + 1:
            high_risk_count += 1
        total_risk += risk['risk_score']
    
    avg_risk = total_risk / max(conv_count, 1)
    
    if avg_risk <= thresholds['safe']:
        safety_status = 'SAFE'
    elif avg_risk <= thresholds['moderate']:
        safety_status = 'ATTENTION'
    else:
        safety_status = 'HIGH RISK'
    
    return {
        'child_id': resolved_child_id,
        'child_name': child_name,
        'safety_status': safety_status,
        'active_conversations': conv_count,
        'open_alerts': open_alerts,
        'high_risk_contacts': high_risk_count,
        'overall_risk_score': round(avg_risk, 1)
    }

@router.get('/parent/conversations')
async def parent_conversations(
    child_id: Optional[str] = Query(None),
    current_user: dict = Depends(require_role('PARENT'))
):
    resolved_child_id = _resolve_child_id(current_user['_id'], child_id)
    if not resolved_child_id:
        return {'conversations': [], 'child_id': None}
    
    db = get_database()
    conversations = list(db.conversations.find({'participants': resolved_child_id}))
    
    result = []
    for conv in conversations:
        contact_id = [p for p in conv['participants'] if p != resolved_child_id]
        contact_name = 'Unknown'
        if contact_id:
            contact = db.users.find_one({'_id': contact_id[0]})
            if contact:
                contact_name = contact.get('name', 'Unknown')
            contact_id = contact_id[0]
        else:
            contact_id = ''
        
        risk = get_conversation_risk_summary(conv['conversation_id'])
        msg_count = db.messages.count_documents({'conversation_id': conv['conversation_id']})
        
        result.append({
            'conversation_id': conv['conversation_id'],
            'child_id': resolved_child_id,
            'contact_name': contact_name,
            'contact_id': contact_id,
            'risk_score': risk['risk_score'],
            'severity': risk['severity'],
            'categories': risk.get('categories', {}),
            'last_message_at': format_timestamp(conv.get('last_message_at')),
            'message_count': msg_count
        })
    
    return {'conversations': result, 'child_id': resolved_child_id}

@router.get('/parent/alerts')
async def parent_alerts(
    child_id: Optional[str] = Query(None),
    status: str = 'all', 
    severity: str = 'all',
    current_user: dict = Depends(require_role('PARENT'))
):
    resolved_child_id = _resolve_child_id(current_user['_id'], child_id)
    if not resolved_child_id:
        return {'alerts': [], 'child_id': None}
    alerts = get_alerts(resolved_child_id, status, severity)
    return {'alerts': alerts, 'child_id': resolved_child_id}

@router.get('/parent/alerts/{alert_id}')
async def parent_alert_detail(alert_id: str, current_user: dict = Depends(require_role('PARENT'))):
    alert = get_alert_by_id(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail='Alert not found')
    return {'alert': alert}

@router.patch('/parent/alerts/{alert_id}/acknowledge')
async def ack_alert(alert_id: str, current_user: dict = Depends(require_role('PARENT'))):
    alert = acknowledge_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail='Alert not found')
    from backend.auth.service import create_audit_log
    create_audit_log(current_user['_id'], 'ALERT_ACKNOWLEDGED', f'Alert {alert_id} acknowledged')
    return {'alert': alert}

@router.patch('/parent/alerts/{alert_id}/resolve')
async def res_alert(alert_id: str, current_user: dict = Depends(require_role('PARENT'))):
    alert = resolve_alert(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail='Alert not found')
    from backend.auth.service import create_audit_log
    create_audit_log(current_user['_id'], 'ALERT_RESOLVED', f'Alert {alert_id} resolved')
    return {'alert': alert}

@router.get('/parent/risk/{conversation_id}')
async def conversation_risk(conversation_id: str, current_user: dict = Depends(require_role('PARENT'))):
    risk = get_conversation_risk_summary(conversation_id)
    return risk

@router.get('/parent/trends/{conversation_id}')
async def conversation_trends(conversation_id: str, current_user: dict = Depends(require_role('PARENT'))):
    trends = get_risk_trends(conversation_id)
    return trends

def _build_settings_response(policy: dict) -> dict:
    return {
        **policy,
        'presets': SENSITIVITY_PRESETS,
        'settings_file': str(SETTINGS_FILE),
    }


@router.get('/parent/settings')
async def get_parent_settings(current_user: dict = Depends(require_role('PARENT'))):
    db = get_database()
    policy = get_monitoring_policy(db, parent_id=current_user['_id'])
    return _build_settings_response(policy)


@router.put('/parent/settings')
@router.post('/parent/settings')
async def update_parent_settings(payload: dict, current_user: dict = Depends(require_role('PARENT'))):
    sensitivity = str(payload.get('sensitivity', settings.SENSITIVITY_MODE)).lower().strip()
    if sensitivity not in SENSITIVITY_PRESETS:
        raise HTTPException(status_code=400, detail='sensitivity must be one of: low, moderate, high')

    raw_threshold = payload.get('alert_threshold')
    alert_threshold = None
    if raw_threshold is not None:
        try:
            alert_threshold = max(15, min(80, int(raw_threshold)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail='alert_threshold must be an integer between 15 and 80')

    raw_cooldown = payload.get('alert_cooldown_minutes')
    cooldown = None
    if raw_cooldown is not None:
        try:
            cooldown = max(5, min(120, int(raw_cooldown)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail='alert_cooldown_minutes must be an integer between 5 and 120')

    realtime_alerts = payload.get('realtime_alerts')
    applied = apply_sensitivity_to_settings(
        sensitivity=sensitivity,
        alert_threshold=alert_threshold,
        realtime_alerts=realtime_alerts,
        alert_cooldown_minutes=cooldown,
        persist_file=True,
    )

    db = get_database()
    db.parent_settings.update_one(
        {'parent_id': current_user['_id']},
        {'$set': {
            'parent_id': current_user['_id'],
            'sensitivity': applied['sensitivity'],
            'alert_threshold': applied['alert_threshold'],
            'realtime_alerts': applied['realtime_alerts'],
            'alert_cooldown_minutes': applied['alert_cooldown_minutes'],
            'risk_thresholds': applied['risk_thresholds'],
            'risk_weights': applied['risk_weights'],
            'updated_at': datetime.utcnow(),
        }},
        upsert=True,
    )
    from backend.database.mongodb import save_mock_db
    save_mock_db()

    from backend.auth.service import create_audit_log
    create_audit_log(
        current_user['_id'],
        'SETTINGS_UPDATED',
        f"Monitoring sensitivity set to {applied['sensitivity']} (cutoff={applied['alert_threshold']}%)"
    )
    return _build_settings_response(applied)

@router.get('/parent/reports')
async def get_reports(
    child_id: Optional[str] = Query(None),
    current_user: dict = Depends(require_role('PARENT'))
):
    resolved_child_id = _resolve_child_id(current_user['_id'], child_id)
    if not resolved_child_id:
        return {
            'child_id': None,
            'child_name': 'None',
            'total_messages': 0,
            'total_alerts': 0,
            'conversations': [],
            'category_distribution': {},
            'generated_at': format_timestamp()
        }
    
    db = get_database()
    child_user = db.users.find_one({'_id': resolved_child_id})
    child_name = child_user.get('name', 'Child') if child_user else 'Child'

    conversations = list(db.conversations.find({'participants': resolved_child_id}))
    
    total_messages = 0
    total_alerts = db.alerts.count_documents({'child_id': resolved_child_id})
    conv_summaries = []
    
    for conv in conversations:
        msg_count = db.messages.count_documents({'conversation_id': conv['conversation_id']})
        total_messages += msg_count
        risk = get_conversation_risk_summary(conv['conversation_id'])
        contact_id = [p for p in conv['participants'] if p != resolved_child_id]
        contact_name = 'Unknown'
        if contact_id:
            contact = db.users.find_one({'_id': contact_id[0]})
            if contact:
                contact_name = contact.get('name', 'Unknown')
        conv_summaries.append({
            'conversation_id': conv['conversation_id'],
            'contact_name': contact_name,
            'message_count': msg_count,
            'risk_score': risk['risk_score'],
            'severity': risk['severity']
        })
    
    # Category distribution across all alerts for this child
    all_alerts = list(db.alerts.find({'child_id': resolved_child_id}))
    category_dist = {}
    for alert in all_alerts:
        for cat in alert.get('categories', []):
            category_dist[cat] = category_dist.get(cat, 0) + 1
    
    return {
        'child_id': resolved_child_id,
        'child_name': child_name,
        'total_messages': total_messages,
        'total_alerts': total_alerts,
        'conversations': conv_summaries,
        'category_distribution': category_dist,
        'generated_at': format_timestamp()
    }

@router.get('/dev/status')
async def dev_status(current_user: dict = Depends(get_current_user)):
    if settings.ENVIRONMENT != 'development':
        raise HTTPException(status_code=403, detail='Only available in development mode')
    
    db = get_database()
    from backend.chat.websocket import manager
    
    # ML model status
    ml_status = {'loaded': False, 'metrics': {}}
    try:
        from backend.monitoring.ml_model import MLClassifier
        clf = MLClassifier()
        ml_status['loaded'] = clf.is_loaded
        ml_status['metrics'] = clf.get_metrics()
    except Exception:
        pass
    
    return {
        'connected_users': len(manager.get_online_users()),
        'online_users': manager.get_online_users(),
        'total_messages': db.messages.count_documents({}),
        'total_conversations': db.conversations.count_documents({}),
        'total_alerts': db.alerts.count_documents({}),
        'total_users': db.users.count_documents({}),
        'ml_model': ml_status,
        'database_status': 'connected',
        'environment': settings.ENVIRONMENT
    }
