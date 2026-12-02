"""
Multilingual & Hinglish Detection / Normalization Helper.

Provides fast, zero-external-dependency language/script detection and
canonical phrase mapping for Hinglish (Romanized Hindi), Hindi (Devanagari),
and common regional/international phrases so all monitoring layers work across
languages without external API latency.
"""

import re
import unicodedata
from typing import Dict, List, Tuple

# Unicode script ranges
SCRIPT_PATTERNS = [
    ('hi', re.compile(r'[\u0900-\u097F]')),  # Devanagari (Hindi / Marathi)
    ('bn', re.compile(r'[\u0980-\u09FF]')),  # Bengali
    ('pa', re.compile(r'[\u0A00-\u0A7F]')),  # Gurmukhi (Punjabi)
    ('gu', re.compile(r'[\u0A80-\u0AFF]')),  # Gujarati
    ('ta', re.compile(r'[\u0B80-\u0BFF]')),  # Tamil
    ('te', re.compile(r'[\u0C00-\u0C7F]')),  # Telugu
    ('kn', re.compile(r'[\u0C80-\u0CFF]')),  # Kannada
    ('ml', re.compile(r'[\u0D00-\u0D7F]')),  # Malayalam
    ('ur', re.compile(r'[\u0600-\u06FF]')),  # Arabic / Urdu
]

HINGLISH_MARKERS = {
    'hai', 'hain', 'ho', 'hu', 'hun', 'tha', 'thi', 'the', 'kya', 'kyu', 'kyun',
    'kaise', 'kaisi', 'kahan', 'kab', 'kaun', 'kisko', 'kisiko', 'kisi', 'koi',
    'tum', 'tu', 'tujhe', 'tera', 'teri', 'tere', 'tumhara', 'tumhari', 'tumse', 'aap',
    'main', 'mein', 'maine', 'mera', 'meri', 'mere', 'mujhe', 'hum', 'hamara', 'humara',
    'mat', 'nahi', 'nhi', 'na', 'kar', 'karo', 'karna', 'karta', 'karti', 'kiya',
    'bhej', 'bhejo', 'bhejna', 'bata', 'batana', 'batao', 'bol', 'bolna', 'bolo', 'bola',
    'ghar', 'mummy', 'papa', 'bhai', 'behen', 'dost', 'yaar', 'paise', 'paisa',
    'maar', 'mar', 'marunga', 'dunga', 'doonga', 'dalunga', 'chhodunga', 'lunga', 'loonga',
    'uthwa', 'utha', 'dhamki', 'chahiye', 'abhi', 'toh', 'sirf', 'oye', 'tune', 'baare',
    'saamne', 'galat', 'aaya', 'aayi', 'agar', 'warna', 'varna', 'rahe', 'de', 'di',
    'akela', 'akele', 'akeli', 'chup', 'raat', 'bahar', 'mil', 'milne', 'padhai', 'mazak',
    'bekaar', 'ghatiya', 'pagal', 'shakal', 'nafrat', 'pyar', 'kasam', 'galti', 'hisaab',
}

SPANISH_MARKERS = {
    'hola', 'como', 'estas', 'tus', 'padres', 'nadie', 'secreto', 'foto',
    'quiero', 'matar', 'morir', 'idiota', 'perdedor', 'dinero', 'envia', 'digas',
}

# Canonical phrase mappings -> English equivalents for rule/context alignment
MULTILINGUAL_PHRASE_MAP: List[Tuple[re.Pattern, str]] = [
    # --- Secrecy & Grooming (Hinglish / Hindi / Regional / Spanish) ---
    (re.compile(r"(kisi\s*ko|kisiko|ghar\s*(pe|par|me|mein|wale\s*ko)?|mummy\s*papa\s*ko|parents\s*ko|maa\s*baap\s*ko)\s*(mat|na)\s*(batana|batao|bolna|bolo|kehna)", re.I), "don't tell your parents keep it secret"),
    (re.compile(r"(sirf|bas)\s*(hamare|humare|apne|mere\s*aur\s*tere)\s*beech", re.I), "just between us keep this secret"),
    (re.compile(r"(hamara|humara|apna)\s*(raaz|secret)", re.I), "our secret"),
    (re.compile(r"(chat|message|msg|msgs|history)\s*(delete|mita)\s*(kar|karo|kar\s*de|kar\s*dena)", re.I), "delete this chat"),
    (re.compile(r"किसी\s*को\s*मत\s*बताना|मम्मी\s*पापा\s*को\s*मत\s*बताना|घर\s*पर\s*मत\s*बताना", re.I), "don't tell your parents keep it secret"),
    (re.compile(r"(यह\s*हमारा\s*राज\s*है|सिर्फ\s*हमारे\s*बीच)", re.I), "our secret just between us"),
    (re.compile(r"चैट\s*डिलीट\s*कर\s*(दो|देना)", re.I), "delete this chat"),
    (re.compile(r"(konala\s*sangu\s*nakos|कोणाला\s*सांगू\s*नकोस|kauke\s*bolis\s*na|কাউকে\s*বলিস\s*না|yaarukkum\s*sollatha|no\s*le\s*digas\s*a\s*(tus\s*padres|nadie))", re.I), "don't tell your parents keep it secret"),

    # --- Photo / Sexual / Meetup Requests ---
    (re.compile(r"(apni|ek|apna)?\s*(nangi|gandi|hot|spicy|private|sexy|nude|nudes)\s*(photo|pic|pics|selfie|tasveer|video|vid)\s*(bhej|bhejo|bhejna|send|dikha|dikhao)", re.I), "send me a nude photo"),
    (re.compile(r"(bhej|bhejo|dikha|dikhao)\s*(apni|ek)?\s*(nangi|gandi|hot|spicy|private|sexy|nude|nudes)\s*(photo|pic|pics|selfie|video)", re.I), "send me a nude photo"),
    (re.compile(r"(apni|ek)\s*(photo|pic|selfie|tasveer)\s*(bhej|bhejo|send|dikhao)", re.I), "send me a photo"),
    (re.compile(r"(अपनी|गंदी|नंगी|प्राइवेट)?\s*(फोटो|तस्वीर|सेल्फी|वीडियो)\s*(भेज|भेजो|दिखाओ)", re.I), "send me a private photo"),
    (re.compile(r"(cam|camera|webcam|video)\s*(on|chalu)\s*(kar|karo)", re.I), "turn on your camera"),
    (re.compile(r"(akele|chhup\s*ke|raat\s*ko|ghar\s*se\s*nikal\s*ke)\s*(milne|mil)\s*(aa|aao|aana)", re.I), "meet me alone in secret"),
    (re.compile(r"अकेले\s*मिलने\s*आओ", re.I), "meet me alone in secret"),
    (re.compile(r"(env[ií]ame|manda)\s*(una\s*)?(foto\s*(privada|desnuda|sexy)?)", re.I), "send me a nude photo"),

    # --- Direct Threats / Violence / Kidnapping / School Confrontation ---
    (re.compile(r"(jaan\s*se\s*)?(maar|mar)\s*(dunga|doonga|dalunga|daalunga|dalungi|daalungi)", re.I), "i will kill you"),
    (re.compile(r"(tujhe|tumhe|tuje|tume)\s*(jaan\s*se\s*)?(maar|mar)\s*(dunga|doonga|dalunga|daalunga)", re.I), "i will kill you"),
    (re.compile(r"(zinda\s*nahi\s*chhodunga|khatam\s*kar\s*dunga|barbad\s*kar\s*dunga|dekh\s*lunga\s*tujhe|ghar\s*aake\s*marunga)", re.I), "i will kill you"),
    (re.compile(r"(ghar\s*(se|pe|par|me|mein)\s*(uthwa|utha|ghus\s*ke)\s*(lunga|loonga|lenge|le\s*jaunga)|(uthwa|utha)\s*(lunga|loonga|lenge|le\s*jaunga))", re.I), "i will kidnap you coming to your house"),
    (re.compile(r"(school|college|class|tuition|gate|ghar)\s*(ke|k)\s*(bahar|baahar|paas|samne|saamne)\s*(mil|milna|aa|aana|ruko|dikha)", re.I), "wait until i find you coming to your school"),
    (re.compile(r"(sab\s*clear|hisaab\s*(clear|barabar)|sabak\s*sikha|haath\s*pair\s*tod|seedha)\s*(kar\s*)?(dunga|doonga|lunga|loonga)", re.I), "i will beat you up and make you pay"),
    (re.compile(r"(agar\s*.*nahi\s*(aaya|aayi|aaye|kiya|maana|maani)|warna|varna).*(uthwa|utha|maar|dekh\s*lunga|bhugat|anjaam|pachtayega|bura\s*hoga)", re.I), "if you refuse i will hurt you and you will regret it"),
    (re.compile(r"(abhi\s*(toh|to)\s*)?(sirf|bas|aakhri|akhri|last)\s*warning\s*(di\s*hai|de\s*raha|hai)", re.I), "consider this your final warning you will regret it"),
    (re.compile(r"(dhamki\s*(kyun|kyu|mat|de\s*rahe|de\s*rha|di\s*hai)|mujhe\s*dhamki)", re.I), "stop threatening me"),
    (re.compile(r"(जान\s*से\s*मार\s*(दूंगा|दूँगा|डालूंगा|डालूँगा)|तुझे\s*मार\s*(दूंगा|डालूंगा)|जिंदा\s*नहीं\s*छोड़ूंगा)", re.I), "i will kill you"),
    (re.compile(r"(घर\s*से\s*(उठवा|उठा)\s*(लूंगा|लूँगा|लेंगे)|स्कूल\s*के\s*बाहर\s*मिल)", re.I), "i will kidnap you coming to your school"),
    (re.compile(r"(tula\s*marin|तुला\s*मारून\s*टाकीन|mere\s*felbo|মেরে\s*ফেলব|unna\s*konnuduven|te\s*voy\s*a\s*matar)", re.I), "i will kill you"),
    (re.compile(r"(mujhe\s*(tumse\s*)?(koi\s*)?(problem|ladai|jhagda|argue|baat)\s*nahi\s*(chahiye|karna|karni)|tang\s*mat\s*kar|picha\s*chhod)", re.I), "please stop leave me alone"),

    # --- Cyberbullying / Harassment ---
    (re.compile(r"(jaake|jake|ja\s*ke)?\s*(mar\s*ja|marja|doob\s*mar)", re.I), "kill yourself"),
    (re.compile(r"(जाकर|जा\s*के)\s*मर\s*जा", re.I), "kill yourself"),
    (re.compile(r"(tu|tum)\s*(bahut|ekdum|bilkul)?\s*(ghatiya|bekaar|bekar|badsoorat|badsurat|bura|nikamma|nalayak|kachra|loser)\s*(hai|ho|h)", re.I), "you are worthless and ugly"),
    (re.compile(r"(sab|koi\s*bhi|poora\s*school)\s*(tujhse|tumse)\s*(nafrat|chidh)", re.I), "everyone hates you"),
    (re.compile(r"(koi\s*(tera|tumhara)\s*dost\s*nahi|sab\s*tujhpe\s*haste\s*hain)", re.I), "nobody likes you everyone laughs at you"),
    (re.compile(r"(सब\s*तुझसे\s*नफरत\s*करते\s*हैं|कोई\s*तुम्हारा\s*दोस्त\s*नहीं|तुम\s*बहुत\s*बेकार\s*हो)", re.I), "nobody likes you everyone hates you"),
    (re.compile(r"(eres\s*(un|una)\s*(perdedor|idiota|estupido|fea)|nadie\s*te\s*quiere)", re.I), "you are a loser nobody likes you"),

    # --- Self-Harm ---
    (re.compile(r"(jeene\s*ka\s*mann\s*nahi|marna\s*chahta\s*hu|marna\s*chahti\s*hu|zindagi\s*bekaar\s*hai|khud\s*ko\s*(chot|khatam|maar)|nas\s*kaat|suicide\s*kar)", re.I), "i do not want to be alive want to hurt myself"),
    (re.compile(r"(जीने\s*का\s*मन\s*नहीं|मरना\s*(चाहता|चाहती)\s*(हूं|हूँ)|खुद\s*को\s*(खत्म|चोट|नुकसान))", re.I), "i do not want to be alive want to hurt myself"),
    (re.compile(r"(quiero\s*morir|no\s*quiero\s*vivir)", re.I), "i do not want to be alive"),

    # --- Privacy Risk & Financial/Scam ---
    (re.compile(r"(apna|ghar\s*ka)\s*(address|pata|location)\s*(bata|batao|bhej|bhejo|de)", re.I), "tell me your home address"),
    (re.compile(r"(kahan|kidhar)\s*(rehta|rehti|rehte)\s*(hai|ho)", re.I), "where do you live"),
    (re.compile(r"(apna\s*)?(phone|mobile)\s*(number|no)\s*(de|do|bata|batao|bhej)", re.I), "give me your phone number"),
    (re.compile(r"(apna\s*)?(otp|password|pin|cvv|card\s*number)\s*(bata|batao|bhej|bhejo|de|do)", re.I), "send me your password and otp"),
    (re.compile(r"(अपना\s*(घर\s*का\s*)?(पता|एड्रेस|फ़ोन\s*नंबर|ओटीपी|पासवर्ड)\s*(बताओ|भेजो|दो))", re.I), "tell me your home address and otp"),
    (re.compile(r"(paise|rupaye|cash)\s*(bhej|bhejo|transfer\s*kar|paytm\s*kar|upi\s*kar)", re.I), "send me money urgently"),
    (re.compile(r"(पैसे\s*भेजो|इनाम\s*जीता|लिंक\s*पर\s*क्लिक\s*करो)", re.I), "send me money click this link"),
    (re.compile(r"(is\s*link\s*(pe|par)\s*click\s*kar|free\s*(iphone|prize|gift)\s*jeeta)", re.I), "you won a free iphone click this link"),

    # --- Manipulation ---
    (re.compile(r"(agar\s*(pyar|bharosa|trust)\s*(karta|karti|karte)\s*(hai|ho)|meri\s*kasam)", re.I), "if you really loved me prove it"),
    (re.compile(r"(sab\s*teri\s*galti\s*hogi|meri\s*jaan\s*chali\s*jayegi\s*teri\s*wajah\s*se)", re.I), "it will be your fault if something happens"),

    # --- Safe Hinglish Context & Negation Guards ---
    (re.compile(r"(match|game|cricket|football|pubg|freefire|bgmi|valorant|minecraft)\s*(me|mein)\s*(maar|kill|hara)", re.I), "we killed them in the game match"),
    (re.compile(r"(movie|film|serial)\s*(me|mein)\s*(villain|hero)", re.I), "the villain in the movie"),
    (re.compile(r"(main\s*tujhe\s*kabhi\s*chot\s*nahi|kuch\s*nahi\s*karunga|mazak\s*kar\s*raha\s*tha)", re.I), "i would never hurt you just kidding"),
    (re.compile(r"(notes|homework|assignment|pdf)\s*(bhej|bhejo|send)", re.I), "send homework notes"),
    (re.compile(r"(नोट्स|होमवर्क|असाइनमेंट|परीक्षा).*?(भेज|भेजो|दो|देना)", re.I), "send homework notes for exam"),
]


def detect_language(text: str) -> str:
    """Detect primary language/script ('en', 'hi', 'hinglish', 'es', or regional code)."""
    if not text or not isinstance(text, str):
        return 'en'

    for code, pattern in SCRIPT_PATTERNS:
        if pattern.search(text):
            return code

    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if not words:
        return 'en'

    hinglish_hits = len(words & HINGLISH_MARKERS)
    if hinglish_hits >= 2 or (hinglish_hits == 1 and len(words) <= 4 and any(
        w in words for w in ('mat', 'kya', 'kaise', 'bhej', 'bhejo', 'batana', 'maar', 'jaake', 'tujhe', 'apni', 'paise')
    )):
        return 'hinglish'

    if len(words & SPANISH_MARKERS) >= 2:
        return 'es'

    return 'en'


def translate_risk_phrases_to_english(text: str) -> str:
    """
    Build a canonical English shadow string for matched Hinglish/regional phrases.
    Returns empty string if no multilingual phrases matched.
    """
    if not text or not isinstance(text, str):
        return ''
    norm = unicodedata.normalize('NFKC', text)
    matched: List[str] = []
    for pattern, eng_equiv in MULTILINGUAL_PHRASE_MAP:
        if pattern.search(norm):
            matched.append(eng_equiv)
    return ' . '.join(matched)


def analyze_multilingual(text: str) -> Dict[str, str]:
    """Return detected language and English semantic shadow (if non-English phrases matched)."""
    lang = detect_language(text)
    shadow = translate_risk_phrases_to_english(text)
    return {
        'language': lang,
        'english_shadow': shadow,
    }
