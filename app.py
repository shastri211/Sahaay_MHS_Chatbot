# ============================================================ 
# SAHAAY — ADVANCED HUMAN-LIKE MENTAL HEALTH CHATBOT (FINAL BUILD)
# Single-file professional version — supports EN / HIN / HINGLISH
# Designed for real-world conversation with deep empathy logic
# ============================================================

import os
import time
import random
import hashlib
import logging
from collections import OrderedDict
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from langdetect import detect as langdetect_detect, DetectorFactory
import re
from difflib import SequenceMatcher
from datetime import datetime
from pathlib import Path
import csv
import smtplib
from email.message import EmailMessage
from flask import send_file, abort

# Basic setup
DetectorFactory.seed = 0
load_dotenv()

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("sahaay-advanced")

app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

# Greeting regex (only greet when user actually says hi/hey etc.)
GREET_RE = re.compile(r'^\s*(hi|hello|hey|hiya|namaste|hii|hey there|yo|good (morning|afternoon|evening))\b', re.I)

# ============================================================
# SECTION 1 — USER SESSION MEMORY
# ============================================================

USER_STATE = {}

def get_state(session_key):
    # session_key is a string identifying a browser session (frontend should send sessionStorage id)
    if session_key not in USER_STATE:
        USER_STATE[session_key] = {
            "greeted": False,
            "messages": 0,
            "recent_replies": [],
            "last_topic": None,
            "name": None,
            "consent_long_term_memory": False,
            "_candidate_name": None,
            "_last_reply_text": None,
            "_last_micro": None,
            "_last_user_text": None,
            "_user_repeat_count": 0,
            "_roleplay_active": False,
            "_roleplay_step": 0,
            "_roleplay_context": None
        }
    return USER_STATE[session_key]


# ============================================================
# SECTION 2 — DEDUPE ENGINE
# ============================================================

DEDUPE_CACHE = OrderedDict()
DEDUPE_WINDOW = 25  # seconds

def prune_dedupe():
    now = time.time()
    for k,(ts,_) in list(DEDUPE_CACHE.items()):
        if now - ts > DEDUPE_WINDOW:
            DEDUPE_CACHE.pop(k,None)

def make_key(session_key,msg):
    h = hashlib.sha256()
    h.update(session_key.encode('utf-8'))
    h.update(b'\x00')
    h.update(msg.encode('utf-8'))
    return h.hexdigest()


# ============================================================
# SECTION 3 — LANGUAGE DETECTION
# ============================================================

HINGLISH_TOKENS = {
    "hai","haan","nahi","theek","achha","acha","mera","meri",
    "tum","aap","bhai","yaar","kya"
}

def detect_language_simple(text):
    if not text: return "en"

    # quick Hindi script detection
    for ch in text:
        if '\u0900' <= ch <= '\u097F':
            return "hin"

    try:
        code = langdetect_detect(text)
    except:
        code = "en"

    if code == "en":
        toks = set(w.strip(".,!?").lower() for w in text.split())
        if len(toks & HINGLISH_TOKENS) >= 2:
            return "hinglish"

    return code

def normalize_lang(pref, detected):
    if pref:
        p = pref.lower()
        if p in ("hi","hin","hindi"):
            return "hin"
        if p in ("hinglish","mix"):
            return "hinglish"
        return "en"
    if detected in ("hi","hin"):
        return "hin"
    if detected == "hinglish":
        return "hinglish"
    return "en"


# ============================================================
# SECTION 4 — REFLECTIVE LISTENING
# ============================================================

REFLECT_TEMPLATES = {
    "en": [
        "It sounds like {focus} has been weighing on you.",
        "I hear that {focus} has affected you deeply.",
        "You're saying {focus} — that seems really heavy.",
        "It seems {focus} has been taking up a lot of space in your mind.",
        "I can tell {focus} has been difficult for you."
    ],
    "hin": [
        "ऐसा लगता है कि {focus} ने आपको बहुत प्रभावित किया है।",
        "लगता है कि {focus} आपके लिए काफ़ी भारी रहा है।",
        "आप कह रहे हैं {focus} — यह सच में मुश्किल लगता है।",
        "यह साफ दिखता है कि {focus} आपको परेशान कर रहा है।"
    ],
    "hinglish": [
        "Lagta hai {focus} tumhe kaafi affect kar raha hai.",
        "Main sun raha/rahi hoon — {focus} tumhare liye heavy lag raha hai.",
        "Yeh lagta hai ki {focus} tumhe distraction aur stress de raha hai.",
        "Tum keh rahe ho {focus} — sach me tough lagta hai."
    ],
}

def extract_focus(text):
    t = text.lower()
    keywords = [
        "depress","anxiety","alone","lonely","cheated","breakup","ex","exam","friend",
        "family","work","job","college","future","worthless","panic","stress","overwhelmed"
    ]
    for kw in keywords:
        if kw in t:
            return kw
    words = text.split()
    if not words:
        return "this"
    return " ".join(words[:3]).strip()

def pick_reflect(text, lang):
    focus = extract_focus(text)
    return random.choice(REFLECT_TEMPLATES.get(lang, REFLECT_TEMPLATES["en"])).format(focus=focus)


# ============================================================
# SECTION 5 — PARAPHRASING
# ============================================================

PARAPHRASE_TEMPLATES = {
    "en": [
        "So you're feeling {focus}, and it's been difficult.",
        "It feels like {focus} has been upsetting you a lot.",
        "You're dealing with {focus}, which must be exhausting.",
        "From what you said, {focus} has been troubling you for a while."
    ],
    "hin": [
        "तो आप {focus} महसूस कर रहे हैं और यह आपके लिए कठिन रहा है।",
        "{focus} आपको परेशान कर रहा है — यह समझ आता है।",
        "आप {focus} से जूझ रहे हैं — यह काफी थकाने वाला होगा।"
    ],
    "hinglish": [
        "Toh tum {focus} feel kar rahe ho aur yeh tough ho raha hai.",
        "{focus} tumhe kaafi disturb kar raha hai, lagta hai.",
        "Tum {focus} se deal kar rahe ho — yeh exhausting hoga."
    ],
}

def pick_paraphrase(text, lang):
    return random.choice(PARAPHRASE_TEMPLATES.get(lang, PARAPHRASE_TEMPLATES["en"])).format(
        focus=extract_focus(text)
    )


# ============================================================
# SECTION 6 — EMOTION INTENSITY + AMPLIFICATION
# ============================================================

INTENSITY_KEYWORDS = {
    "severe": ["suicidal","kill myself","want to die","end my life","hopeless"],
    "moderate": ["anxious","panic","overwhelmed","panic attack","very stressed"],
    "mild": ["sad","down","low","tired","lonely"],
}

AMP_TEMPLATES = {
    "en": {
        "mild":["I can see this has been bothering you."],
        "moderate":["This sounds overwhelming — it's understandable to feel shaken."],
        "severe":["This sounds incredibly heavy. I'm really sorry you're feeling this way."]
    },
    "hin": {
        "mild":["मुझे लग रहा है कि यह आपको परेशान कर रहा है।"],
        "moderate":["यह बहुत भारी लग रहा है — ऐसा महसूस करना समझ में आता है।"],
        "severe":["यह बहुत कठिन लगता है। मुझे अफ़सोस है कि आप ऐसा महसूस कर रहे हैं।"]
    },
    "hinglish": {
        "mild":["Lagta hai yeh tumhe bother kar raha hai."],
        "moderate":["Yeh kaafi overwhelming lag raha hai — understandable hai."],
        "severe":["Yeh bahut heavy lag raha hai. Mujhe bura laga sunke."]
    },
}

def detect_intensity(text):
    t = text.lower()
    for lvl in ("severe","moderate","mild"):
        for k in INTENSITY_KEYWORDS[lvl]:
            if k in t:
                return lvl
    return "mild"

def pick_amp(text, lang):
    lvl = detect_intensity(text)
    return random.choice(AMP_TEMPLATES.get(lang, AMP_TEMPLATES["en"])[lvl])


# ============================================================
# SECTION 7 — VALIDATION
# ============================================================

VALIDATION_TEMPLATES = {
    "en":[
        "Your feelings make sense.",
        "It's understandable to feel like this.",
        "Your emotions are completely valid.",
        "You're not wrong for feeling this way.",
    ],
    "hin":[
        "आपकी भावनाएँ पूरी तरह से जायज़ हैं।",
        "ऐसा महसूस करना बिल्कुल सामान्य है।",
        "आपकी भावनाएँ महत्वपूर्ण हैं।"
    ],
    "hinglish":[
        "Tumhara feel karna bilkul valid hai.",
        "Aisa feel karna natural hai.",
        "Tum galat nahi ho — yeh real emotions hain."
    ],
}

def pick_valid(lang):
    return random.choice(VALIDATION_TEMPLATES.get(lang, VALIDATION_TEMPLATES["en"]))


# ============================================================
# SECTION 8 — MICRO-COUNSELLING QUESTIONS
# ============================================================

MICRO_QUESTIONS = {
    "en":[
        "What part of this feels hardest right now?",
        "When did this start getting heavier?",
        "What helps you even a little?",
        "Is there someone supportive you can talk to?",
        "Would you like a short grounding exercise?"
    ],
    "hin":[
        "अभी इसमें आपके लिए सबसे कठिन क्या है?",
        "ये भावनाएँ कब से भारी लगने लगीं?",
        "क्या कोई चीज़ है जो थोड़ी मदद करती है?",
        "क्या आप किसी भरोसेमंद व्यक्ति से बात कर सकते हैं?"
    ],
    "hinglish":[
        "Isme tumhe sabse tough kya lag raha hai?",
        "Yeh kab se heavy feel ho raha hai?",
        "Kuch aisi cheezein jo thoda help karti hon?",
        "Kya koi trusted person hai jisse baat kar sako?"
    ],
}

def pick_micro(lang):
    return random.choice(MICRO_QUESTIONS.get(lang, MICRO_QUESTIONS["en"]))


# ============================================================
# SECTION 9 — TOPIC DETECTION
# ============================================================

TOPIC_KEYWORDS = {
    "relationship":{"breakup","cheated","cheating","ex","gf","bf","partner","girlfriend","boyfriend"},
    "academic":{"exam","college","test","marks","grades","assign"},
    "friendship":{"friend","ignored","group","betray"},
    "loneliness":{"alone","lonely","isolated"},
    "selfworth":{"worthless","useless","failure","not enough"},
    "anxiety":{"anxiety","anxious","panic","scared"},
    "depression":{"depressed","empty","numb","hopeless"},
    "suicidal":{"suicide","kill myself","want to die"},
}

def detect_topic(text):
    t = text.lower()
    for topic,kws in TOPIC_KEYWORDS.items():
        for k in kws:
            if k in t:
                return topic
    return "general"


# ============================================================
# SECTION 10 — FILLERS, REFRAMES, REPETITION ENGINE
# ============================================================

PACING_FILLERS = {
    "en":["I see...","Hmm...","Okay...","Go on..."],
    "hin":["समझ गया/गई...","हूँ...","ठीक है..."],
    "hinglish":["Hmm...","Samajh raha/rahi hoon...","Theek hai..."],
}

def pick_filler(lang):
    return random.choice(PACING_FILLERS.get(lang, PACING_FILLERS["en"]))

REFRAMES = {
    "en":[
        "This moment doesn’t define your worth.",
        "Sometimes pain points to needs that deserve care."
    ],
    "hin":[
        "यह आपकी कीमत तय नहीं करता।",
        "कभी-कभी दर्द किसी ज़रूरत का संकेत होता है।"
    ],
    "hinglish":[
        "Yeh tumhari value decide nahi karta.",
        "Kabhi-kabhi pain batata hai ki koi zaroorat puri nahi ho rahi."
    ],
}

def pick_reframe(lang):
    return random.choice(REFRAMES.get(lang, REFRAMES["en"]))

def similar(a,b,t=0.85):
    return SequenceMatcher(None,a,b).ratio() > t

def add_recent_reply(state, reply):
    state["recent_replies"].append(reply)
    if len(state["recent_replies"]) > 8:
        state["recent_replies"].pop(0)

def is_repetitive(state, candidate):
    return any(similar(candidate, r, 0.88) for r in state["recent_replies"])


# ============================================================
# SECTION 11 — NAME CAPTURE
# ============================================================

NAME_INTENTS = ["my name is","i am","i'm","call me","i'm called","i am called"]

def extract_name(text):
    low = text.lower()
    for phrase in NAME_INTENTS:
        if phrase in low:
            i = low.find(phrase)
            tail = text[i+len(phrase):].strip(" ,.!?'\"")
            if tail:
                n = ''.join(ch for ch in tail.split()[0] if ch.isalpha())
                if n:
                    return n.capitalize()
    return None


# ============================================================
# SECTION 12 — FALLBACKS
# ============================================================

FALLBACK_VARIANTS = {
    "en":[
        "Thank you for sharing. What part of this feels hardest?",
        "I really appreciate you opening up. What hurts the most right now?",
        "You're carrying a lot — what has been weighing on you most?"
    ],
    "hin":[
        "धन्यवाद। इसमें आपके लिए सबसे कठिन क्या है?",
        "शेयर करने के लिए धन्यवाद — सबसे ज़्यादा तकलीफ किससे होती है?"
    ],
    "hinglish":[
        "Thanks for sharing. Sabse tough kya lag raha hai?",
        "Tumne open up kiya — sabse zyada kya hurt kar raha hai?"
    ],
}

def pick_fallback(lang):
    return random.choice(FALLBACK_VARIANTS.get(lang, FALLBACK_VARIANTS["en"]))


# ============================================================
# SECTION 13 — CRISIS DETECTION
# ============================================================

CRISIS_KEYWORDS = {
    "suicide","kill myself","want to die","end my life","i will kill myself"
}

SOFT_CRISIS = [
    "i can't do this","i don't want to exist","i wish i could disappear",
    "life is pointless","i'm tired of everything"
]

def check_direct_crisis(text):
    t = text.lower()
    return any(k in t for k in CRISIS_KEYWORDS)

def check_soft_crisis(text):
    t = text.lower()
    return any(p in t for p in SOFT_CRISIS)


CRISIS_HELPLINES = {
    "IN":[
        {"title":"India Emergency","phone":"112","desc":"Immediate danger"},
        {"title":"iCALL Counselling","phone":"9152987821","desc":"Mental health support"}
    ]
}


# ============================================================
# SECTION 14 — MAIN REPLY ASSEMBLY (HIGHLY ADVANCED)
# ============================================================

def _roleplay_partner_line(step, lang, context):
    # Very small set of partner lines for practice. Extendable.
    bank = {
        "en": [
            "What do you mean? Why are you accusing me?",
            "I didn't think it was a big deal, it's in the past.",
            "Okay, I'm sorry — I didn't mean to hurt you."
        ],
        "hin": [
            "क्या मतलब? तुम मुझ पर इल्जाम लगा रही हो?",
            "मैंने सोचा ये बड़ी बात नहीं है, वो तो बीत चुका है।",
            "ठीक है, मुझे माफ़ कर दो — मेरा मतलब आपको चोट पहुँचाना नहीं था।"
        ],
        "hinglish": [
            "Kya matlab? Tum mujhe accuse kar rahi ho?",
            "Maine socha choti si baat thi, beet gayi.",
            "Theek hai, sorry — mera matlab tumhe hurt karna nahi tha."
        ]
    }
    lines = bank.get(lang, bank["en"])
    return lines[step % len(lines)]

def assemble_reply(user_text, lang, state):
    # Role-play active? handle quick interactive practice mode.
    if state.get("_roleplay_active"):
        # user is practicing a short line; provide partner response and quick feedback
        user = user_text.strip()
        if not user:
            return {
                "text": {
                    "en":"Try typing one short sentence you'd like to practice saying.",
                    "hin":"कृपया एक छोटी लाइन लिखें जिसे आप अभ्यास करना चाहेंगे।",
                    "hinglish":"Ek choti si line type karo jise tum practice karna chahte ho."
                }[lang]
            }
        # generate partner line and brief feedback
        step = state.get("_roleplay_step",0)
        partner_line = _roleplay_partner_line(step, lang, state.get("_roleplay_context"))
        state["_roleplay_step"] = step + 1
        # quick neutral feedback (encouraging)
        feedback = {
            "en": f"Good attempt. Your line: \"{user}\" — that was clear. Partner reply: \"{partner_line}\". If you'd like, try a slightly softer 'I' statement next time.",
            "hin": f"ठीक प्रयास। आपकी पंक्ति: \"{user}\" — यह स्पष्ट था। जवाब: \"{partner_line}\"। चाहें तो अगली बार थोड़ा नरम 'I' स्टेटमेंट आज़माएँ।",
            "hinglish": f"Accha try. Tumne kaha: \"{user}\" — clear tha. Partner bola: \"{partner_line}\". Agar chaho to thoda softer 'I' statement try karo."
        }[lang]
        return {"text": feedback}

    # Track repetitions
    if state["_last_user_text"] == user_text:
        state["_user_repeat_count"] += 1
    else:
        state["_user_repeat_count"] = 0
    state["_last_user_text"] = user_text

    parts = []

    # filler
    if random.random() < 0.35:
        parts.append(pick_filler(lang))

    # reflect or paraphrase
    if state["_user_repeat_count"] >= 1:
        parts.append(pick_paraphrase(user_text, lang))
    else:
        parts.append(pick_reflect(user_text, lang))

    parts.append(pick_amp(user_text, lang))
    parts.append(pick_valid(lang))

    # detect topic (use last topic as fallback for context)
    topic_now = detect_topic(user_text)
    topic = topic_now if topic_now != "general" else (state.get("last_topic") or "general")
    state["last_topic"] = topic

    # detect "how to confront/talk" (context-aware)
    txt = user_text.lower()
    confront_phrases = [
        "how to talk","how do i talk","how to confront","don't know how to talk",
        "dont know how to talk","i can't talk","i dont know how to confront",
        "dont know how to confront","confront her","confront him","confront them",
        "how to tell","how to tell her","how to tell him","don't know how to tell",
        "i don't know how to confront","i dont know how to tell"
    ]

    recent_topic_is_relationship = (state.get("last_topic") == "relationship" or topic == "relationship")

    if (any(p in txt for p in confront_phrases) or (recent_topic_is_relationship and
        any(word in txt for word in ["confront","how to","tell","talk","dont know","don't know","can't talk","cant talk"]))):
        # give concrete guidance
        if lang == "en":
            steps = (
                "You can start softly: “Can we talk for a minute? There's something affecting me.” "
                "Use 'I' statements: “I felt hurt when I learned what happened.” "
                "Be specific, keep it brief, and avoid accusation language. If it feels too heated, pause and return later."
            )
            script = "A simple line you can use: “I want to talk about something that hurt me. When I found out, I felt really shaken.”"
        elif lang == "hin":
            steps = (
                "धीरे से शुरू करें: “क्या हम थोड़ी देर बात कर सकते हैं? कुछ ऐसी बात है जो मुझे परेशान कर रही है।” "
                "‘I’ स्टेटमेंट का उपयोग करें: “जब मुझे ये पता चला तो मुझे बहुत बुरा लगा।” "
                "विशेष रूप से बताएं कि आपको क्या महसूस हुआ और आप क्या बदलना चाहते हैं।"
            )
            script = "उदाहरण: “एक बात है जिसने मुझे चोट पहुँचाई — क्या हम इसके बारे में बात कर सकते हैं?”"
        else:
            steps = (
                "Soft start: “Kya hum thodi der baat kar sakte hain? Ek baat hai jo mujhe hurt kar rahi hai.” "
                "Use 'I' statements: “Mujhe bura laga jab mujhe ye pata chala.” "
                "Be calm and specific; if emotions spike, suggest pausing and rescheduling."
            )
            script = "Line: “Mujhe ek baat share karni hai jo mujhe hurt kar rahi hai. Kya hum baat kar sakte hain?”"

        reply = pick_reflect(user_text, lang) + " " + pick_valid(lang) + " " + steps + " " + script

        # offer role-play practice
        if lang == "en":
            reply += " If you'd like, we can role-play a short script so you can practice what to say. Say 'yes' to try practice."
        elif lang == "hin":
            reply += " यदि आप चाहें तो हम एक छोटी भूमिका-अभ्यास कर सकते हैं ताकि आप अभ्यास कर सकें — 'हाँ' कहें तो शुरू करें।"
        else:
            reply += " Agar chaho to thoda role-play kar sakte hain jise practice ke liye 'haan' bol do."

        add_recent_reply(state, reply)
        state["_last_reply_text"] = reply
        return reply

    # If user accepts role-play start
    if not state.get("_roleplay_active") and user_text.lower().strip() in {"yes","haan","y","sure","ok","okay","please","haanji","yea"}:
        # only activate if the last reply offered roleplay recently
        recent = " ".join(state.get("recent_replies")[-3:])
        if "role-play" in recent or "role play" in recent or "role-play" in (state.get("_last_reply_text") or "") or "roleplay" in recent:
            state["_roleplay_active"] = True
            state["_roleplay_step"] = 0
            state["_roleplay_context"] = {"seed": extract_focus(state.get("_last_user_text",""))}
            rp_start = {
                "en":"Great — let's practice. Say one short line you'd like to try (one sentence). I'll respond as the other person.",
                "hin":"ठीक है — चलिए अभ्यास करते हैं। एक छोटी लाइन कहें जिसे आप कहना चाहेंगे। मैं दूसरे व्यक्ति का जवाब दूँगा/दूंगी।",
                "hinglish":"Theek hai — practice karte hain. Ek choti line bolo, main partner ka jawab dunga/dungi."
            }[lang]
            add_recent_reply(state, rp_start)
            return rp_start

    # micro-question selection
    micro = pick_micro(lang)

    # topic adjustments
    if topic == "relationship":
        micro = {
            "en":"Would you like to tell me what happened between you two?",
            "hin":"क्या आप बताना चाहेंगे कि आपके बीच क्या हुआ?",
            "hinglish":"Partner ke saath kya hua, bataoge?"
        }[lang]

    if topic == "loneliness":
        micro = {
            "en":"When did you start feeling this lonely?",
            "hin":"आपको ये अकेलापन कब से महसूस हो रहा है?",
            "hinglish":"Kab se itna lonely feel ho raha hai?"
        }[lang]

    parts.append(micro)

    # occasional reframe
    if random.random() < 0.25:
        parts.append(pick_reframe(lang))

    # warmth
    if random.random() < 0.35:
        parts.append({
            "en":"Thank you for opening up.",
            "hin":"शेयर करने के लिए धन्यवाद।",
            "hinglish":"Share karne ke liye thanks."
        }[lang])

    candidate = " ".join(p for p in parts if p)

    # repetition escape
    if is_repetitive(state, candidate):
        candidate = pick_fallback(lang)

    # store & scope note
    add_recent_reply(state, candidate)
    state["_last_reply_text"] = candidate

    if state["messages"] % 6 == 0:
        candidate += "\n\n" + {
            "en":"I'm here to support you, but I'm not a substitute for professional help.",
            "hin":"मैं आपका साथ देने के लिए हूँ, पर यह पेशेवर सहायता का विकल्प नहीं है।",
            "hinglish":"Main support ke liye hoon — professional help ka replacement nahi."
        }[lang]

    return candidate


# ============================================================
# SECTION 15 — GREETINGS, FOLLOW-UPS, CLOSING
# ============================================================

GREETINGS = {
    "en":"Hello — I'm Sahaay. I'm here with you. How are you feeling today?",
    "hin":"नमस्ते — मैं सहायता हूँ। मैं आपके साथ हूँ। आप कैसा महसूस कर रहे हैं?",
    "hinglish":"Hello — main Sahaay hoon. Main tumhare saath hoon. Aaj kaisa feel ho raha hai?"
}

FOLLOW_UP = {
    "en":"Thanks for sharing. What’s been on your mind lately?",
    "hin":"धन्यवाद। हाल में आपके मन में क्या चल रहा है?",
    "hinglish":"Thanks. Lately tumhare dimaag me kya chal raha hai?"
}

CLOSINGS = {
    "en":[
        "Take care — I'm here whenever you want to talk.",
        "I'm glad you shared this with me today."
    ],
    "hin":[
        "ध्यान रखें — जब चाहें बात कर सकते हैं।",
        "आपने साझा किया — धन्यवाद।"
    ],
    "hinglish":[
        "Take care yaar — main hamesha yahin hoon.",
        "Share karne ke liye thanks — khayal rakhna."
    ],
}


# ============================================================
# SECTION 16 — ROUTES
# ============================================================

@app.route("/")
def index():
    # provide year for base.html footer
    return render_template("index.html", year=datetime.now().year)

@app.route("/ping")
def ping():
    return jsonify({"ok":True})

@app.route("/resources")
def resources():
    """Render the resources page with helplines and guidance."""
    return render_template("resources.html", year=datetime.now().year, title="Resources — Sahaay")

@app.route("/privacy")
def privacy():
    """Render the privacy / data policy page."""
    return render_template("privacy.html", year=datetime.now().year, title="Privacy & Data — Sahaay")
def send_contact_email(name, email, message, pref, ts):
    """Send an email alert to ALERT_RECIPIENT if SMTP env vars are configured.
    Returns True on success, False on failure or if not configured."""
    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    pwd  = os.getenv("SMTP_PASS")
    to   = os.getenv("ALERT_RECIPIENT")

    if not (host and user and pwd and to):
        # SMTP not configured — silently skip
        log.info("SMTP not configured; skipping contact email alert")
        return False

    try:
        msg = EmailMessage()
        msg["Subject"] = f"Sahaay contact form: {name}"
        msg["From"] = user
        msg["To"] = to
        body = f"Time: {ts}\nName: {name}\nEmail: {email}\nLanguage: {pref}\n\nMessage:\n{message}"
        msg.set_content(body)

        s = smtplib.SMTP(host, port, timeout=10)
        s.starttls()
        s.login(user, pwd)
        s.send_message(msg)
        s.quit()
        log.info("Contact email sent to %s", to)
        return True
    except Exception as e:
        log.exception("Failed to send contact email: %s", e)
        return False

CONTACT_CSV = Path("contacts.csv")

@app.route("/contact", methods=["POST"])
def contact_receiver():
    """
    Accepts JSON post:
    {
      "name": "...",
      "email": "...",
      "message": "...",
      "prefLang": "...",
      "consent": true,
      "ts": "ISO time"
    }
    Saves to contacts.csv and returns {"ok":True}
    """
    try:
        data = request.get_json(force=True)
        # basic validation
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip()
        message = (data.get("message") or "").strip()
        pref = data.get("prefLang") or ""
        consent = bool(data.get("consent"))
        ts = data.get("ts") or ""
        # require minimal fields
        if not name or not email or not message or not consent:
            return jsonify({"ok": False, "error": "missing_fields"}), 400

        # ensure file exists with header
                # ensure file exists with header
        newfile = not CONTACT_CSV.exists()
        with CONTACT_CSV.open("a", newline='', encoding="utf-8") as fh:
            writer = csv.writer(fh)
            if newfile:
                writer.writerow(["ts","name","email","prefLang","message"])
            writer.writerow([ts, name, email, pref, message])

        # attempt to send an email alert (best-effort)
        try:
            send_contact_email(name, email, message, pref, ts)
        except Exception:
            log.exception("send_contact_email failed (continuing)")

        return jsonify({"ok": True})

    except Exception as e:
        log.exception("Contact save failed: %s", e)
        return jsonify({"ok": False, "error": "server_error"}), 500
# --- END: Contact form receiver ---
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")

@app.route("/admin/download-contacts")
def download_contacts():
    tok = request.args.get("token", "")
    if not ADMIN_TOKEN or tok != ADMIN_TOKEN:
        abort(403)
    if not CONTACT_CSV.exists():
        return ("", 204)
    return send_file(str(CONTACT_CSV), as_attachment=True, download_name="contacts.csv")

@app.route("/get")
def get_response():
    user_text = request.args.get("msg","").strip()
    lang_pref = request.args.get("lang","").strip()

    # prefer session param from frontend if present, otherwise use remote_addr
    session_key = request.args.get("session") or request.remote_addr or "local"

    # do not dedupe empty queries
    if not user_text:
        return jsonify({"reply":"Say hi — I'm here to listen.","crisis":False})

    prune_dedupe()
    key = make_key(session_key, user_text)

    if key in DEDUPE_CACHE:
        return jsonify(DEDUPE_CACHE[key][1])

    state = get_state(session_key)
    # increment message count for this session BEFORE evaluating follow-up rules
    state["messages"] += 1

    detected = detect_language_simple(user_text)
    lang = normalize_lang(lang_pref, detected)

    # Name extraction / consent
    name = extract_name(user_text)
    if name and not state["name"] and not state["_candidate_name"]:
        state["_candidate_name"] = name
        reply = {
            "en":f"Thanks, {name}. Should I remember your name for future chats?",
            "hin":f"धन्यवाद, {name}. क्या मैं आपका नाम भविष्य के लिए याद रखूँ?",
            "hinglish":f"Thanks {name}. Kya main tumhara naam future me yaad rakhu?"
        }[lang]
        payload={"reply":reply,"crisis":False}
        DEDUPE_CACHE[key] = (time.time(), payload)
        return jsonify(payload)

    # accept simple confirmations for name saving (language variations included)
    if state["_candidate_name"] and user_text.lower().strip() in {"yes","haan","ok","okay","sure","yep","ya","haanji","yaar","please"}:
        state["name"] = state["_candidate_name"]
        state["consent_long_term_memory"] = True
        state["_candidate_name"] = None
        reply = {
            "en":f"Got it — I'll remember your name, {state['name']}.",
            "hin":f"ठीक है — मैं आपका नाम याद रखूँगा/रखूँगी, {state['name']}.",
            "hinglish":f"Theek hai — main tumhara naam yaad rakhunga, {state['name']}."
        }[lang]
        payload={"reply":reply,"crisis":False}
        DEDUPE_CACHE[key] = (time.time(), payload)
        return jsonify(payload)

    if state["_candidate_name"] and user_text.lower().strip() in {"no","nah","nahi","nope","na"}:
        state["_candidate_name"] = None
        reply = {
            "en":"No problem — I won’t save your name.",
            "hin":"कोई बात नहीं — मैं आपका नाम याद नहीं रखूँगा।",
            "hinglish":"Theek hai — main naam save nahi karunga."
        }[lang]
        payload={"reply":reply,"crisis":False}
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    # Crisis immediate checks
    if check_direct_crisis(user_text) or detect_topic(user_text) == "suicidal":
        msg = {
            "en":"I’m really sorry you’re feeling this way. Are you safe right now?",
            "hin":"मुझे बहुत दुख है कि आप ऐसा महसूस कर रहे हैं। क्या आप सुरक्षित हैं?",
            "hinglish":"Bahut bura laga ye sunkar. Kya tum safe ho?"
        }[lang]
        payload={"reply":msg,"crisis":True,"resources":CRISIS_HELPLINES["IN"]}
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    if check_soft_crisis(user_text):
        msg = {
            "en":"This feels really heavy. Are you safe? I can share helplines if needed.",
            "hin":"यह बहुत भारी लगता है। क्या आप सुरक्षित हैं? ज़रूरत हो तो मैं हेल्पलाइन दे सकता/सकती हूँ।",
            "hinglish":"Yeh kaafi heavy lag raha hai. Kya tum safe ho? Chaho to helplines bataun?"
        }[lang]
        payload={"reply":msg,"crisis":True}
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    # Greeting: only if user actually greeted and not greeted earlier in this session
    if GREET_RE.match(user_text) and not state["greeted"]:
        state["greeted"] = True
        reply = GREETINGS[lang]
        payload={"reply":reply,"crisis":False}
        add_recent_reply(state, reply)
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    # Second message follow-up: if this is the second message from user in session, prompt a follow-up
    if state["messages"] == 2:
        reply = FOLLOW_UP[lang]
        payload={"reply":reply,"crisis":False}
        add_recent_reply(state, reply)
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    # Closing
    closing_words = ["bye","goodbye","see you","good night","ok bye"]
    if any(k in user_text.lower() for k in closing_words):
        reply = random.choice(CLOSINGS[lang])
        payload={"reply":reply,"crisis":False}
        add_recent_reply(state, reply)
        DEDUPE_CACHE[key]=(time.time(),payload)
        return jsonify(payload)

    # Main reply assembly
    result = assemble_reply(user_text, lang, state)

    # assemble_reply may return either a string or a dict (roleplay helper returns dict in function)
    if isinstance(result, dict) and "text" in result:
        reply_text = result["text"].get(lang, list(result["text"].values())[0])
    elif isinstance(result, dict) and "text" not in result:
        # if roleplay returned raw object earlier, try text field
        reply_text = str(result)
    else:
        reply_text = result

    # Personalization
    if state["name"] and state["consent_long_term_memory"] and random.random() < 0.35:
        reply_text = f"{state['name']}, {reply_text}"

    # Repetition escape
    if is_repetitive(state, reply_text):
        reply_text = pick_fallback(lang)

    payload={"reply":reply_text,"crisis":False}
    add_recent_reply(state, reply_text)
    DEDUPE_CACHE[key]=(time.time(),payload)
    return jsonify(payload)


# ============================================================
# SECTION 17 — RUN
# ============================================================

if __name__ == "__main__":
    log.info("Sahaay running at http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
