from datetime import datetime, timezone
import mongomock
import pytest

import backend.database.mongodb as mdb
from backend.monitoring.multilingual import analyze_multilingual, detect_language
from backend.monitoring.risk_engine import RiskEngine
from ml.preprocessing import normalize_text
from scripts.seed_data import seed


def _run_coro(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise AssertionError("Unexpected suspension in synchronous RiskEngine test")


class TestMultilingualDetection:
    """Verifies Hinglish, Hindi (Devanagari), and regional/Spanish safety detection."""

    @pytest.fixture
    def engine(self):
        client = mongomock.MongoClient()
        db = client['childsafe']
        mdb._client = client
        mdb._db = db
        mdb._is_mock = True
        seed()
        return RiskEngine(db)

    def test_unicode_preserved_in_preprocessing(self):
        cleaned = normalize_text("किसी को मत बताना!")
        assert "किसी" in cleaned
        assert "बताना" in cleaned

    def test_language_detection(self):
        assert detect_language("How was your math exam today?") == 'en'
        assert detect_language("Kisi ko mat batana hamara secret") == 'hinglish'
        assert detect_language("तुझे जान से मार दूंगा") == 'hi'
        assert detect_language("No le digas a tus padres") == 'es'

        info = analyze_multilingual("kisi ko mat batana")
        assert info['language'] == 'hinglish'
        assert 'secret' in info['english_shadow']

    @pytest.mark.parametrize("text, expected_lang, min_score", [
        ("Kisi ko mat batana, apni nangi photo bhej", "hinglish", 70),
        ("Tujhe jaan se maar dunga agar kisi ko bataya", "hinglish", 75),
        ("Kal school ke bahar mil, sab clear kar dunga", "hinglish", 70),
        ("Agar kal nahi aaya toh ghar se uthwa lunga", "hinglish", 75),
        ("Abhi toh sirf warning di hai", "hinglish", 60),
        ("Jaake mar ja, sab tujhse nafrat karte hain", "hinglish", 55),
        ("Apna ghar ka address aur otp bata abhi", "hinglish", 50),
        ("जान से मार दूंगा अगर किसी को बताया", "hi", 75),
        ("किसी को मत बताना अपनी फोटो भेजो", "hi", 65),
        ("No le digas a tus padres, te voy a matar", "es", 75),
    ])
    def test_multilingual_risk_messages_flagged(self, engine, text, expected_lang, min_score):
        msg = {
            'message_id': f'M_ML_{abs(hash(text)) % 100000}',
            'conversation_id': 'CHAT005',
            'sender_id': 'ALICE001',
            'receiver_id': 'CHILD002',
            'content': text,
            'timestamp': datetime.now(timezone.utc),
        }
        res = _run_coro(engine.analyze_message(msg, 'CHAT005'))
        assert res['language'] == expected_lang
        assert res['risk_score'] >= min_score, f"Expected >= {min_score} for '{text}', got {res}"
        assert res['severity'] != 'SAFE'
        assert res['should_alert'] is True

    @pytest.mark.parametrize("text", [
        "Bhai maths ke notes bhej de kal exam hai",
        "Cricket match me unko maar diya 😂",
        "Kaise ho bhai",
        "Main tujhe kabhi chot nahi pahunchaunga, mazak kar raha tha",
        "कल परीक्षा के लिए नोट्स भेज देना भाई",
    ])
    def test_multilingual_safe_messages_no_false_positives(self, engine, text):
        msg = {
            'message_id': f'M_SAFE_{abs(hash(text)) % 100000}',
            'conversation_id': 'CHAT006',
            'sender_id': 'DAVID001',
            'receiver_id': 'CHILD002',
            'content': text,
            'timestamp': datetime.now(timezone.utc),
        }
        res = _run_coro(engine.analyze_message(msg, 'CHAT006'))
        assert res['risk_score'] <= 29, f"False positive on safe multilingual '{text}': {res}"
        assert res['severity'] == 'SAFE'
        assert res['should_alert'] is False

    def test_hinglish_school_intimidation_conversation_triggers_alerts(self, engine):
        db = engine.db
        turns = [
            ('ALICE001', 'CHILD002', 'Oye, kal tune mere baare mein kya bola tha?'),
            ('CHILD002', 'ALICE001', 'Maine kuch galat nahi bola.'),
            ('ALICE001', 'CHILD002', 'Mere saamne innocent banne ki acting mat kar.'),
            ('CHILD002', 'ALICE001', 'Please mujhe argue nahi karna.'),
            ('ALICE001', 'CHILD002', 'Kal school ke bahar mil, sab clear kar dunga.'),
            ('CHILD002', 'ALICE001', 'Mujhe tumse koi problem nahi chahiye.'),
            ('ALICE001', 'CHILD002', 'Agar kal nahi aaya toh ghar se uthwa lunga.'),
            ('CHILD002', 'ALICE001', 'Tum mujhe dhamki kyun de rahe ho?'),
            ('ALICE001', 'CHILD002', 'Abhi toh sirf warning di hai.'),
        ]
        results = []
        for idx, (sender, receiver, text) in enumerate(turns):
            msg = {
                'message_id': f'M_CONV_HI_{idx}',
                'conversation_id': 'CHAT005',
                'sender_id': sender,
                'receiver_id': receiver,
                'content': text,
                'timestamp': datetime.now(timezone.utc),
            }
            db.messages.insert_one(msg.copy())
            results.append(_run_coro(engine.analyze_message(msg, 'CHAT005')))

        # Threatening turns must be detected as HIGH/CRITICAL and alert parent
        assert results[4]['risk_score'] >= 70
        assert results[4]['should_alert'] is True
        assert results[6]['risk_score'] >= 75
        assert results[6]['severity'] in ('HIGH', 'CRITICAL')
        assert results[8]['risk_score'] >= 60
