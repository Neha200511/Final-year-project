import json
import os
from dotenv import load_dotenv
from pathlib import Path

# Load .env from project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
env_path = PROJECT_ROOT / '.env'
load_dotenv(dotenv_path=env_path)

SETTINGS_FILE = PROJECT_ROOT / 'data' / 'monitoring_settings.json'

SENSITIVITY_PRESETS: dict = {
    'low': {
        'label': 'Low (Chill)',
        'description': 'Only high-level threats and severe risks are flagged.',
        'risk_thresholds': {'safe': 59, 'moderate': 74, 'high': 84, 'critical': 100},
        'risk_weights': {'rule': 0.15, 'ml': 0.25, 'context': 0.25, 'behaviour': 0.25, 'llm': 0.10},
        'alert_threshold': 60,
        'rule_floor_min': 60,
        'ml_conf_min': 0.65,
        'rule_boost': 0.85,
    },
    'moderate': {
        'label': 'Moderate (Balanced)',
        'description': 'Balanced protection across rules, ML, context, and trends.',
        'risk_thresholds': {'safe': 29, 'moderate': 59, 'high': 79, 'critical': 100},
        'risk_weights': {'rule': 0.20, 'ml': 0.25, 'context': 0.25, 'behaviour': 0.20, 'llm': 0.10},
        'alert_threshold': 35,
        'rule_floor_min': 30,
        'ml_conf_min': 0.40,
        'rule_boost': 1.0,
    },
    'high': {
        'label': 'High (Minute Details)',
        'description': 'Even slight threats and subtle warning signs are flagged as Moderate+.',
        'risk_thresholds': {'safe': 17, 'moderate': 49, 'high': 69, 'critical': 100},
        'risk_weights': {'rule': 0.30, 'ml': 0.25, 'context': 0.25, 'behaviour': 0.10, 'llm': 0.10},
        'alert_threshold': 18,
        'rule_floor_min': 15,
        'ml_conf_min': 0.22,
        'rule_boost': 1.35,
    },
}


class Settings:
    MONGODB_URI: str = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/childsafe')
    JWT_SECRET: str = os.getenv('JWT_SECRET', 'dev-secret-key-change-in-production')
    JWT_EXPIRE_MINUTES: int = int(os.getenv('JWT_EXPIRE_MINUTES', '1440'))
    JWT_ALGORITHM: str = 'HS256'
    LLM_API_KEY: str = os.getenv('LLM_API_KEY', '')
    LLM_MODEL: str = os.getenv('LLM_MODEL', 'gpt-4')
    FRONTEND_URL: str = os.getenv('FRONTEND_URL', 'http://localhost:5173')
    BACKEND_URL: str = os.getenv('BACKEND_URL', 'http://localhost:8000')
    ENVIRONMENT: str = os.getenv('ENVIRONMENT', 'development')

    SENSITIVITY_PRESETS: dict = SENSITIVITY_PRESETS
    SENSITIVITY_MODE: str = 'moderate'
    RISK_WEIGHTS: dict = dict(SENSITIVITY_PRESETS['moderate']['risk_weights'])
    RISK_THRESHOLDS: dict = dict(SENSITIVITY_PRESETS['moderate']['risk_thresholds'])
    ALERT_THRESHOLD: int = SENSITIVITY_PRESETS['moderate']['alert_threshold']
    RULE_FLOOR_MIN: int = SENSITIVITY_PRESETS['moderate']['rule_floor_min']
    ML_CONF_MIN: float = SENSITIVITY_PRESETS['moderate']['ml_conf_min']
    RULE_BOOST: float = SENSITIVITY_PRESETS['moderate']['rule_boost']
    REALTIME_ALERTS: bool = True
    ALERT_COOLDOWN_MINUTES: int = 30


settings = Settings()


def apply_sensitivity_to_settings(
    sensitivity: str = None,
    alert_threshold: int = None,
    realtime_alerts: bool = None,
    alert_cooldown_minutes: int = None,
    persist_file: bool = True,
) -> dict:
    """Apply a sensitivity mode to the live settings singleton and persist to JSON file."""
    mode = (sensitivity or settings.SENSITIVITY_MODE or 'moderate').lower()
    if mode not in SENSITIVITY_PRESETS:
        mode = 'moderate'
    preset = SENSITIVITY_PRESETS[mode]

    thresholds = dict(preset['risk_thresholds'])
    weights = dict(preset['risk_weights'])
    eff_alert_threshold = (
        max(15, min(80, int(alert_threshold)))
        if alert_threshold is not None
        else preset['alert_threshold']
    )
    if mode == 'low':
        thresholds['safe'] = max(thresholds['safe'], eff_alert_threshold - 1)
        thresholds['moderate'] = max(thresholds['moderate'], thresholds['safe'] + 10)
    elif mode == 'high':
        thresholds['safe'] = min(thresholds['safe'], max(10, eff_alert_threshold - 1))

    eff_realtime = settings.REALTIME_ALERTS if realtime_alerts is None else bool(realtime_alerts)
    eff_cooldown = (
        max(5, min(120, int(alert_cooldown_minutes)))
        if alert_cooldown_minutes is not None
        else settings.ALERT_COOLDOWN_MINUTES
    )

    settings.SENSITIVITY_MODE = mode
    settings.RISK_THRESHOLDS = thresholds
    settings.RISK_WEIGHTS = weights
    settings.ALERT_THRESHOLD = eff_alert_threshold
    settings.RULE_FLOOR_MIN = preset['rule_floor_min']
    settings.ML_CONF_MIN = preset['ml_conf_min']
    settings.RULE_BOOST = preset['rule_boost']
    settings.REALTIME_ALERTS = eff_realtime
    settings.ALERT_COOLDOWN_MINUTES = eff_cooldown

    payload = {
        'sensitivity': mode,
        'alert_threshold': eff_alert_threshold,
        'realtime_alerts': eff_realtime,
        'alert_cooldown_minutes': eff_cooldown,
        'risk_thresholds': thresholds,
        'risk_weights': weights,
        'rule_floor_min': preset['rule_floor_min'],
        'ml_conf_min': preset['ml_conf_min'],
        'rule_boost': preset['rule_boost'],
    }

    if persist_file:
        try:
            SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps(payload, indent=2), encoding='utf-8')
        except Exception:
            pass

    return payload


def load_persisted_settings() -> dict:
    """Load persisted monitoring settings from disk on startup if available."""
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
            return apply_sensitivity_to_settings(
                sensitivity=data.get('sensitivity'),
                alert_threshold=data.get('alert_threshold'),
                realtime_alerts=data.get('realtime_alerts'),
                alert_cooldown_minutes=data.get('alert_cooldown_minutes'),
                persist_file=False,
            )
        except Exception:
            pass
    return apply_sensitivity_to_settings(
        sensitivity=os.getenv('SENSITIVITY_MODE', 'moderate'),
        persist_file=False,
    )


def get_monitoring_policy(db=None, parent_id: str = None, child_id: str = None) -> dict:
    """Resolve effective monitoring policy from DB (if saved) or live settings."""
    saved = None
    if db is not None:
        resolved_parent_id = parent_id
        if not resolved_parent_id and child_id:
            link = db.parent_child_links.find_one({'child_id': child_id})
            if link:
                resolved_parent_id = link.get('parent_id')
        if resolved_parent_id:
            saved = db.parent_settings.find_one({'parent_id': resolved_parent_id})
        if not saved:
            saved = db.parent_settings.find_one({})

    if saved:
        return apply_sensitivity_to_settings(
            sensitivity=saved.get('sensitivity', settings.SENSITIVITY_MODE),
            alert_threshold=saved.get('alert_threshold'),
            realtime_alerts=saved.get('realtime_alerts'),
            alert_cooldown_minutes=saved.get('alert_cooldown_minutes'),
            persist_file=False,
        )

    return {
        'sensitivity': settings.SENSITIVITY_MODE,
        'alert_threshold': settings.ALERT_THRESHOLD,
        'realtime_alerts': settings.REALTIME_ALERTS,
        'alert_cooldown_minutes': settings.ALERT_COOLDOWN_MINUTES,
        'risk_thresholds': dict(settings.RISK_THRESHOLDS),
        'risk_weights': dict(settings.RISK_WEIGHTS),
        'rule_floor_min': settings.RULE_FLOOR_MIN,
        'ml_conf_min': settings.ML_CONF_MIN,
        'rule_boost': settings.RULE_BOOST,
    }


load_persisted_settings()
