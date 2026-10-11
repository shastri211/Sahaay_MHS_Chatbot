# 🧭 Sahaay — Multilingual Mental Health Support Assistant

**Empathetic • Bilingual • Grounding-Aware • Privacy-First**

Sahaay is a multilingual mental-health support assistant built for accessibility, empathy, and cultural sensitivity.
It supports English, Hindi, and Hinglish, detects user emotion, performs reflective listening, and guides users through grounding techniques — all while preserving privacy through a stateless, session-based design.

This project includes:

- 🧠 Advanced conversational intelligence (custom logic, NOT generic LLM replies)
- 🌐 Responsive modern website (hero section, features, resources, chatbot panel)
- 💬 Fully functional chat system integrated with Flask
- 🔥 Emotion detection + micro-counselling + crisis safety checks
- 📝 Contact form with backend CSV storage
- 📱 PWA support (installable web app)
- 🎨 Beautiful UI with gradients, orbs, glassmorphism, and smooth animations

## 🚀 Features

### 🗣 1. Bilingual & Hinglish Support

- Detects whether the user speaks English, Hindi, or Hinglish
- Auto-normalizes language preference
- Chatbot replies using the correct tone, script, and cultural style

### ❤️ 2. Empathetic, Human-Like Responses

Includes:

- reflective listening
- paraphrasing
- emotional validation
- micro-counselling
- topic-aware follow-ups
- intensity-level amplification (mild / moderate / severe)
- repetition awareness

### 🛟 3. Crisis Sensitivity

If the user expresses severe emotional distress:

- chatbot detects crisis signals
- responds gently
- provides helpline resources

### 🔒 4. Privacy-First Design

- No login required
- No cloud data stored
- Contact messages stored locally in `contacts.csv`

### 🔧 5. Easy Backend Integration

Built with:

- Flask + CORS
- Pure Python conversational engine
- Works offline after caching (PWA)

## 📂 Project Structure

```
Sahaay_MHS_Chatbot/
│
├── app.py                 # Main Flask app + chatbot logic
├── intents.json           # Intent data used by the training scripts
├── requirements.txt
│
├── static/
│   ├── styles.css         # Frontend styling
│   ├── app.js             # Chat + UI interactions
│   ├── sw.js              # Service Worker (PWA)
│   ├── manifest.json      # PWA manifest
│   └── img/               # Logos and icons
│
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── resources.html
│   └── privacy.html
│
└── Project_archive/       # Model training scripts and notebook
```

`contacts.csv` is created at runtime when the first contact form is submitted. It is git-ignored.

## 🛠 Installation

**1. Clone the project**

```bash
git clone https://github.com/shastri211/Sahaay_MHS_Chatbot.git
cd Sahaay_MHS_Chatbot
```

**2. Create a virtual environment**

```bash
python -m venv mental_env
mental_env\Scripts\activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure environment variables**

Create a `.env` file (git-ignored) with the values you need, for example `ADMIN_TOKEN` for downloading the contact list, and the `SMTP_*` / `ALERT_RECIPIENT` settings if you want email alerts.

**5. Run the server**

```bash
python app.py
```

**6. Visit the app**

http://127.0.0.1:5000/

## 💬 Chatbot Highlights

### ✔️ Real conversational intelligence

Not just rule-based — uses:

- topic detection
- paraphrasing
- reflective templates
- emotional amplification
- memory (within session)
- fallback avoidance (dedupe engine)

### ✔️ Supports grounding exercises

User can tap the Grounding button, chatbot guides breathing + stabilization.

### ✔️ Handles sensitive topics carefully

Warns user clearly, avoids unsafe advice, and encourages seeking real-world help.

## 📨 Contact Form (Google-Forms-Like Backend)

All user messages sent through the website are stored automatically in `contacts.csv`:

```
ts, name, email, prefLang, message
```

Easy for teachers, supervisors, or reviewers to verify functionality.

## 📱 PWA (Installable App)

The website works as:

- installable mobile/web app
- with offline caching
- controlled via `manifest.json` + `sw.js`

Shows an "Install App" button automatically if compatible.

## 🤝 Contributors

**Chavi Shastri** — IT Engineering Student. Design, logic, testing, documentation.

## 🙏 Acknowledgements

Sahaay started from the open-source [Rogendo/Mental-health-Chatbot](https://github.com/Rogendo/Mental-health-Chatbot) by Peter Rogendo (Flask + intent-classifier chatbot). The original project has no license, so all credit for that foundation belongs to the original author. The conversation engine, bilingual (English/Hindi/Hinglish) emotion and crisis handling, web UI, PWA support, contact flow and training scripts in this repository were written or substantially reworked for Sahaay.

Originally built in November 2025; the repository history was reorganised in October 2026.

## 📄 License

This project is for academic and personal use.
Not intended to replace professional mental-health services.

## ⭐ Final Note

Sahaay was built thoughtfully to support users with emotional struggles while ensuring a respectful, culturally aligned, privacy-safe experience.
