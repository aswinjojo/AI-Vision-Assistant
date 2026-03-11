# Conversational Vision Assistant

A full-stack real-time application where a user clicks **Start Conversation**, speaks naturally while pointing their webcam at objects, and receives intelligent spoken and text responses in a chat thread. The system listens to what the user says, captures the current camera frame, and uses OpenAI's GPT-4o-mini vision model to answer — with full conversation memory across turns, persistent turn storage, and a live observability dashboard.

**[Watch the demo →](https://youtu.be/LcbvKIGiKhc)**

---

## Features

### Backend — Python / FastAPI

- **WebSocket endpoint** (`/ws`) for real-time, low-latency conversation turns.
- **REST endpoint** (`/analyze`) for single-turn audio + image processing.
- **Health check endpoint** (`/health`) reporting per-pipeline-component status (`transcription`, `vision`, `tts`).
- **Two-path transcription architecture:**
  - *Primary path:* Browser-side transcription via the Web Speech API (zero transcription latency).
  - *Fallback path:* Backend transcription via OpenAI Whisper when raw audio is sent.
- **Vision pipeline** using OpenAI GPT-4o-mini (Chat Completions with image input).
- **Conversation memory** — up to 6 prior turns from the same session are injected into the GPT-4o-mini prompt as chat history, enabling follow-up questions and contextual references without any model changes.
- **Text-to-Speech (TTS)** — assistant responses are synthesised to MP3 audio via the OpenAI TTS API (`tts-1`) and delivered inline in the WebSocket response as a base64 data URL. Controlled by the `TTS_ENABLED` environment variable.
- **Persistent conversation storage** — every turn (transcript, response, latencies, errors) is saved to a SQLite database (`conversations.db`) via SQLAlchemy ORM, keyed by session ID.
- **Structured JSON logging** per pipeline step with latency timing, written to a dedicated per-session log file under `backend/logs/`.
- **Meaningful error identification** — every error response names the pipeline step that failed (`transcription`, `vision`, `tts`, etc.).

### Frontend — React + TypeScript

- **Start / Stop Conversation** button activating webcam and microphone.
- **Live webcam preview** alongside the chat thread.
- **Real-time chat UI** showing:
  - User's transcribed speech — displayed immediately when the user stops speaking.
  - Live interim transcript while the user is mid-sentence.
  - Assistant response with an animated typing indicator while waiting.
- **TTS audio playback** — the assistant's MP3 reply is played automatically on receipt. A new response cancels any in-progress audio.
- **Observability dashboard** — a toggleable panel below the main UI showing:
  - Per-step latency (`vision`, `tts`, `total`) for the last 10 turns, colour-coded by threshold (green < 2 s, amber < 4 s, red ≥ 4 s). Transcription is omitted because it runs in the browser (zero backend latency).
  - A running log of the last 5 pipeline errors with step, message, and timestamp.
- **Health status badges** polling `/health` every 30 s.

---

## Prerequisites

| Component | Requirement |
|---|---|
| Python | 3.10 or higher |
| Node.js | 18 or higher |
| OpenAI API key | Required — set in `backend/.env` |
| Browser | Chrome or Edge (Web Speech API support required) |

---

## Setup & Running Locally

### 1. Clone the repository

```bash
git clone <repo-url>
cd vision-assistant
```

### 2. Backend setup

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Copy the environment template and add your OpenAI key:

```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

Edit `backend/.env`:

```env
OPENAI_API_KEY=sk-your-key-here

# Optional overrides (defaults shown)
OPENAI_TRANSCRIPTION_MODEL=whisper-1
OPENAI_VISION_MODEL=gpt-4o-mini
OPENAI_TTS_MODEL=tts-1
OPENAI_TTS_VOICE=alloy        # alloy | echo | fable | onyx | nova | shimmer
TTS_ENABLED=true              # set to false to skip TTS and save API cost
OPENAI_ORG=                   # leave blank if not using an org key
```

Start the backend:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The SQLite database (`backend/conversations.db`) is created automatically on first start.

### 3. Frontend setup

```bash
cd ../frontend
npm install
npm run dev
```

The dev server starts at `http://localhost:5173` by default.

### 4. Open the app

Navigate to `http://localhost:5173` in Chrome or Edge, click **Start Conversation**, grant webcam and microphone permissions, and start talking. Click **Dashboard** in the controls bar to view per-step latency and error history.

---

## Backend Dependencies

| Package | Version | Purpose |
|---|---|---|
| `fastapi` | 0.115.5 | Web framework + WebSocket support |
| `uvicorn[standard]` | 0.32.1 | ASGI server |
| `openai` | ≥ 1.0.0 | Whisper transcription + GPT-4o-mini vision + TTS |
| `pydantic` | 2.9.2 | Request/response data models |
| `python-dotenv` | 1.0.1 | `.env` file loading |
| `python-multipart` | 0.0.17 | Multipart file upload support (`/analyze`) |
| `websockets` | 12.0 | WebSocket transport layer |
| `sqlalchemy` | ≥ 2.0 | SQLite ORM for persistent conversation storage |

Full list with pinned versions: `backend/requirements.txt`.

---

## Project Structure

```
vision-assistant/
├── backend/
│   ├── main.py               # App factory — middleware + router registration
│   ├── config.py             # All environment variable access (incl. TTS settings)
│   ├── database.py           # SQLAlchemy engine, TurnRecord ORM model, init_db()
│   ├── pipeline.py           # Turn orchestration (transcribe → vision + memory)
│   ├── health_check.py       # Per-component health aggregation
│   ├── repositories.py       # ConversationRepository ABC + InMemory + SQLite impls
│   ├── logging_config.py     # JSON structured logging + per-session file handlers
│   ├── dependencies.py       # Shared singleton instances (SqliteConversationRepository)
│   ├── utils.py              # Data URL decode/MIME helpers
│   ├── requirements.txt
│   ├── .env.example
│   ├── conversations.db      # SQLite database (auto-created, gitignored)
│   ├── routers/
│   │   ├── health.py         # GET /health
│   │   └── conversation.py   # WebSocket /ws + POST /analyze (TTS wired here)
│   ├── services/
│   │   ├── client.py         # OpenAI client singleton + health probes
│   │   ├── transcription.py  # Whisper transcription wrapper
│   │   ├── vision.py         # GPT-4o-mini vision wrapper (history-aware)
│   │   └── tts.py            # OpenAI TTS wrapper → MP3 bytes
│   ├── models/
│   │   ├── pipeline.py       # ConversationTurn, TurnLatencies (incl. tts_ms), PipelineError
│   │   ├── health.py         # ComponentStatus, HealthStatus
│   │   └── conversation.py   # Conversation, Message
│   └── logs/                 # Per-session JSON log files (auto-created)
├── frontend/
│   └── src/
│       ├── App.tsx
│       ├── config.ts         # Backend URL configuration
│       ├── styles.css        # Includes dashboard panel styles
│       ├── types/
│       │   └── index.ts      # All shared TypeScript types
│       ├── utils/
│       │   └── latency.ts    # latencyColor, fmtMs, ring-buffer constants
│       ├── hooks/
│       │   ├── useWebSocket.ts          # WS connect / disconnect / send
│       │   ├── useSpeechRecognition.ts  # Web Speech API + debounce + TTS mute guard
│       │   ├── useTtsPlayback.ts        # Audio element lifecycle
│       │   └── useHealthPoll.ts         # /health polling
│       └── components/
│           ├── VideoChat.tsx            # Coordinator — wires hooks + sub-components
│           ├── ChatThread.tsx           # Chat messages + scroll-to-bottom
│           ├── HealthBadges.tsx         # Health status badges
│           └── ObservabilityDashboard.tsx # Latency table + error list
├── README.md
└── ARCHITECTURE.md
```

---

## Assumptions

- **Browser-side transcription is the primary path.** The Web Speech API (Chrome/Edge) performs transcription in the browser. Raw audio is never sent to the backend in normal operation. The backend Whisper path remains available as a fallback.
- **Single-user per session.** Each WebSocket connection maps to one `session_id`; turns within the session share that ID for memory and storage. There is no authentication or multi-tenancy.
- **CORS is open (`*`).** Intentional for local development. Restrict origins before any deployment.
- **TTS adds latency.** The OpenAI TTS API adds ~300–800 ms per turn. Set `TTS_ENABLED=false` to skip it during development or latency-sensitive testing.
- **Conversation history is last 6 turns.** The memory window is capped to keep the GPT-4o-mini prompt bounded. Adjustable via `_MAX_HISTORY_TURNS` in `services/vision.py`.

---

For technical reasoning behind each architectural decision, see [`ARCHITECTURE.md`](./ARCHITECTURE.md).
