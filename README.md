# Yaari: bolo, Yaari sambhal lega

**A voice-first business assistant for India's kirana stores and repair/service shops.**

**▶ Live demo: https://voice-agent-yaari.onrender.com/** (use Chrome or Edge; the free server can take about a minute to wake up). The live demo runs the limited offline fallback; for full Gemini Live conversation, run it locally with your Gemini API key (see [Run it](#run-it)).

Small businesses in Bharat run on spoken promises: *"bike kal shaam tak ready"*, *"Saturday 11 baje AC service"*, *"Sharma ji ka 450 udhaar"*, *"rice khatam, supplier ko bolo"*. These promises live in the owner's memory or a notebook, and when one slips, money and trust slip with it.

With Yaari, the owner just **speaks**, in Hinglish, **Tenglish (Telugu + English)** or English, and Yaari:

- **Records** every promise: udhaar/payments (khata), job cards with deadlines, home visits, deliveries, supplier orders
- **Acts** on them: prepares WhatsApp "your bike is ready" messages, payment reminders, supplier orders, and late-job apologies on its own
- **Briefs** the owner every day: what's due, what's late, who owes money, plus one suggestion ("Deepak ka ₹600 15 din se baaki hai. Reminder bhejun?")
- **Builds trust**: reads back what was actually saved, asks for a spoken "haan" on large amounts, asks "kaunse Sharma?" when a name is unclear, and supports voice undo ("galat ho gaya, hatao")

### Khatabook remembers money. Yaari keeps promises.

Khata apps record what a customer owes. Yaari records what the **shop** promised, and makes sure it keeps its word:

- **Overpromise alarm:** before Yaari writes a new promise on a day that's already full, it stops the owner:
  *"Ruko! Kal pehle se 4 kaam ka promise hai, aur pichle 30 din mein 2 promise late hue. Phir bhi kal likhun, ya parso shaam 6 baje kar dun?"*
  The owner answers "haan" (keep it), "parso subah" (another day), "dusra din" (Yaari's suggestion) or "nahi".
- **Bharosa score:** every promise records when it was actually met. The dashboard shows how many promises were kept on time in the last 30 days (🤝 Bharosa 88%), and the daily briefing reads it out.
- **Late-job apologies:** when a deadline passes, Yaari drafts the "thoda aur samay lagega" WhatsApp to the customer without being asked.
- **Counter privacy:** nothing is recorded until the owner says "Suno Yaari".

## Run it

```bash
cp .env.example .env      # then put your Gemini API key in .env (recommended)
docker compose up --build
```

Open **http://localhost:3000**, then click a demo shop (🛒 Kirana or 🔧 Service) and tap the mic once.

Yaari's main voice mode is **Gemini Live**. If no key is set, the app still starts, in a **limited offline fallback** that understands everyday shop sentences (credit, payments, dues, deliveries, jobs, orders, undo, daily plan) but not free-form conversation. A banner at the top shows which mode is running.

**Hands-free:** say **"Suno Yaari"** to start and **"Bas Yaari"** to stop. Until you say "Suno Yaari", nothing is sent anywhere; customer chatter at the counter is not recorded. You can say it in one breath: *"Suno Yaari, Sharma ji ka 450 udhaar"*. Prefer tapping? Switch off **Hands-free** for tap-to-talk.
Use Chrome or Edge for the mic in offline mode.

Demo logins: `9000000001` (kirana) / `9000000002` (service), PIN `1234`. Use **↺ Reset demo** to restore the sample data.

**Telugu:** in the service shop, pick **Telugu / Tenglish** from the language menu next to the mic. Speech recognition switches to Telugu, and every reply, the briefing, the dashboard and the WhatsApp drafts switch to Tenglish (Telugu written in English letters, mixed with English shop words, the way owners type on WhatsApp).

### Two voice modes

| Mode | When | How it works |
|---|---|---|
| **Gemini Live** (main) | `GEMINI_API_KEY` set | Real-time speech in and out over one WebSocket, with interruption (barge-in). Gemini calls Yaari's 14 business tools; every write goes through the same services layer. |
| **Offline fallback** (limited) | Key missing, or Gemini unavailable | Browser speech recognition (`hi-IN` / `te-IN` / `en-IN`) → Yaari's built-in Hinglish + Tenglish engine (understands Devanagari and Telugu script, number words like *"paanch hazaar"* / *"aidu vandalu"*, and times like *"kal shaam 6 baje"* / *"repu saayantram 6 gantalaku"*) → browser text-to-speech. Multi-turn: confirmations, clarifications, "haan" after suggestions, answers to the overpromise alarm. Covers everyday shop phrasings with any customer name; free-form speech needs Gemini Live. |

To enable Gemini Live: `cp .env.example .env`, add your key from Google AI Studio, then `docker compose up --build`.
Check it headlessly with `python scripts/live_smoke_test.py`.

## Try saying

**Kirana:** "Sharma ji ne 450 ka saamaan udhaar liya" · "Gupta ji ne 500 diye" · "Kiska kitna paisa baaki hai?" → "haan" · "Pooja ka paanch hazaar udhaar" → "haan pakka" · "Galat ho gaya, hatao" · "Rice bags khatam, supplier ko order karo" · "Purana hisaab: Kamla ji 1200, Raju 500" · "Aaj ka plan batao"

**Service shop:** "Ravi ki bike ka brake pad badalna hai, kal shaam tak ready, 800 lagenge 300 advance" (tomorrow is already full, so the **overpromise alarm** asks first) → "parso subah" · "Saturday 11 baje Kumar sir ke ghar AC service" · "Anita ki Activa ready hai" (prepares a WhatsApp message to Anita) · "Deepak le gaya gaadi" · "Aaj kya pending hai?" · "Bharosa score kitna hai?"

**Service shop in Tenglish:** "Ravi bike brake pad maarchaali, repu saayantram lopu ready, 800 avutundi" → "ellundi udayam" · "Sanivaaram 11 gantalaku Kumar sir intiki AC service" · "Anita Activa ready ayyindi" · "Deepak bandi teesukellaadu" · "Deepak 600 ichaadu" · "Evariki entha baaki?" → "avunu" · "Brake pad 10 aipoyaayi, order pettu" · "Bharosa score entha?" · "Tappu, teeseyi"

## Architecture

```
Browser (mic, speaker, dashboard)
  ├─ Offline: SpeechRecognition ─► POST /api/command ─► engine.py (rules) ─┐
  └─ Live:    PCM 16k ─► WS /ws ─► Gemini Live (tool calls) ─► agent.py ───┤
                                                                           ▼
                                              services.py (khata, jobs, visits, orders, undo, briefing)
                                                                           │
                       automation loop (every 60s): late jobs ─► follow-ups, visits ─► confirmations
                                                                           ▼
                                                                SQLite (data/yaari.db)
```

| File | What it does |
|---|---|
| `app/services.py` | Business logic: promises, khata, job lifecycle, overpromise alarm, Bharosa score, supplier routing, undo history, daily briefing, suggestions, automations |
| `app/engine.py` | Offline Hinglish/Tenglish intent engine with multi-turn state |
| `app/i18n.py` | Every spoken reply and WhatsApp draft in Hinglish and Tenglish |
| `app/textutil.py` | Devanagari and Telugu → Latin transliteration, phonetic name matching, Hindi and Telugu number words, natural date/time parsing, ₹ formatting |
| `app/agent.py` | Gemini Live session, tool declarations, system prompt built from the shop's live data |
| `app/main.py` | FastAPI: auth (phone + PIN, sessions), REST, WebSocket, background automations |
| `frontend/` | Dashboard, voice UI, live audio pipeline |

## What it depends on

| Dependency | Used for | If it gets costly or stops working |
|---|---|---|
| Gemini Live API | Conversational voice and tool calling | Offline fallback keeps everyday shop sentences working if Gemini is down or too costly. Longer term: swap to Sarvam speech-to-text/text-to-speech + any LLM behind the same tool layer |
| Browser Web Speech API | Offline speech-to-text and text-to-speech (`hi-IN`, `te-IN`) | Typed input always works; on-device speech models later |
| WhatsApp (`wa.me` links) | Sending customer messages | Prototype opens a pre-filled chat. Production: WhatsApp Business Cloud API |

## Limitations (prototype)

- Messages are prepared as WhatsApp drafts, not auto-sent (sending needs WhatsApp Business API approval).
- The offline engine covers the common Hinglish and Tenglish phrasings. Gemini Live handles free-form speech.
- Telugu is offered for repair/service shops; kirana stays Hinglish for now. Switching a demo shop's language reloads its sample data in that language.
- Shop capacity for the overpromise alarm is a fixed default (4 promises a day for service shops, 3 deliveries for kirana); a per-shop setting is planned.
- "Registered voice only" (speaker verification) is planned, not built.
