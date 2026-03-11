# Architecture Decision Document
## Conversational Vision Assistant

---

## 1. Streaming Architecture

### How data flows from browser to backend and back

The system uses a single **WebSocket connection** (`/ws`) for the entire conversation session. When the user clicks *Start Conversation*, the browser opens one persistent WebSocket and keeps it open until the user stops.

**Per-turn data flow:**

```
Browser                                    Backend
  │                                           │
  │── JSON { text, frame } ────────────────►  │  decode frame
  │                                           │  fetch history (SQLite)
  │                                           │  → vision_answer(frame, text, history)
  │                                           │  persist turn → SQLite
  │                                           │  → synthesize_speech(response)   [TTS]
  │◄─────────── JSON { transcription,         │
  │              assistant_response,          │
  │              audio (base64 MP3),          │
  │              latencies, turnId } ─────────│
```

Each message sent to the backend contains:
- `text` — the transcribed user speech (produced by the browser's Web Speech API)
- `frame` — a JPEG image captured from the live webcam at the moment the user stopped speaking, encoded as a base64 data URL

Each response from the backend contains:
- `transcription` — echoed user text
- `assistant_response` — GPT-4o-mini's answer
- `audio` — base64-encoded MP3 data URL (`data:audio/mp3;base64,…`), present when TTS is enabled
- `latencies` — per-step timing in milliseconds (`transcription_ms`, `vision_ms`, `tts_ms`, `total_ms`)
- `error` (optional) — the pipeline step that failed and a human-readable message

**Why WebSocket over HTTP polling or WebRTC:**

| Protocol | Trade-off |
|---|---|
| WebSocket ✅ | Single persistent connection, low overhead per message, works in all modern browsers without plugins |
| HTTP per turn | Higher latency (new TCP handshake per turn), simpler but not suitable for real-time |
| WebRTC | Optimal for raw audio/video streams but adds significant complexity (STUN/TURN servers, SDP negotiation) — overkill when the browser already handles transcription |

The fallback path (`{ audio: <data-url>, frame }`) also uses the same WebSocket, allowing the backend to transcribe via Whisper if the browser cannot use the Web Speech API.

---

## 2. Vision API & Processing Pipeline

### Choice: OpenAI GPT-4o-mini via Chat Completions API

GPT-4o-mini was chosen for vision because:
- **Native multimodal input** — accepts image + text in a single API call with no separate embedding or preprocessing step.
- **Low cost** — significantly cheaper than GPT-4o while maintaining sufficient quality for object identification and Q&A.
- **Simple integration** — one HTTP call; no model hosting, GPU, or local inference required.

**Alternatives considered:**

| Option | Trade-off |
|---|---|
| GPT-4o | Higher accuracy but 3–5× the cost per call |
| Google Gemini | Comparable capability but adds a second provider dependency |
| Local VLM (LLaVA, etc.) | Zero API cost but requires GPU hardware and adds significant DevOps complexity |

**Conversation memory injection:**

Prior turns from the same session are injected into the `messages` array as plain text before the current image-bearing user message. Only text from prior turns is replayed (no prior images) to avoid exponential token growth. The window is capped at `_MAX_HISTORY_TURNS = 6` turns, which provides sufficient context for typical follow-up questions while keeping prompt size bounded.

```python
# services/vision.py — simplified
messages = [system_prompt]
for turn in history[-6:]:
    if turn.transcript:
        messages.append({"role": "user",      "content": turn.transcript})
    if turn.assistant_response:
        messages.append({"role": "assistant", "content": turn.assistant_response})
messages.append({"role": "user", "content": [text_part, image_part]})
```

**Latency impact:**

The round trip to GPT-4o-mini takes approximately 1–3 seconds depending on response length. Adding TTS synthesis adds ~300–800 ms. Both are dominated by network I/O to OpenAI's infrastructure. Latency is partly masked by showing the user's message in the chat immediately when they stop speaking.

**API failure handling:**

Failures in `services/vision.py` catch `APITimeoutError` and `APIError`, log the step with latency, and raise a typed `RuntimeError`. The pipeline (`pipeline.py`) catches this, records a `PipelineError(step=PipelineStep.VISION)`, and still returns a `ConversationTurn` — the WebSocket handler sends the structured error back to the frontend with the step identified.

---

## 3. Audio Pipeline

### How speech is captured and transcribed

**Primary path — Browser-side (Web Speech API):**

The Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) runs entirely in the browser. It produces both interim (live) and final (confirmed) transcription results as the user speaks.

End-of-speech detection works as follows:
1. The `onresult` handler accumulates final results into `finalTranscriptRef`.
2. On every new final result, a **600 ms debounce timer** is reset.
3. When the timer fires (600 ms of silence with no new final results), the accumulated text is sent to the backend immediately — without waiting for the recognition session to fully end.

This approach eliminates the 1–3 second delay that would result from waiting for the browser's internal `onend` event (which fires only after a longer silence detection window).

**Why Web Speech API over backend Whisper as primary:**

| Approach | Trade-off |
|---|---|
| Web Speech API ✅ | Zero transcription latency (runs in the browser), no audio bytes sent over the network, works well for English conversational speech |
| OpenAI Whisper (backend) | Higher accuracy for non-English or noisy audio, but adds 500ms–2s transcription latency and requires sending raw audio bytes over WebSocket |

The backend Whisper path is retained as a fallback: if a client sends `{ audio: <data-url> }` instead of `{ text }`, `pipeline.py` routes the request through Whisper automatically.

**TTS audio output (Tier 2):**

After the vision model returns its text response, `routers/conversation.py` calls `services/tts.py::synthesize_speech()` which issues a `client.audio.speech.create()` call to the `tts-1` model. The resulting MP3 bytes are base64-encoded and included as `audio` in the WebSocket response payload.

**Why inline base64 over a separate audio URL:**

| Approach | Trade-off |
|---|---|
| Inline base64 ✅ | Single round-trip; no second HTTP request from client; no need for temporary file hosting |
| Signed URL (S3/GCS) | Enables streaming playback for long audio; adds infrastructure complexity unwarranted at this scale |
| WebSocket binary frame | Avoids base64 overhead but requires multiplexing binary and JSON on the same socket |

The generated audio is fed to `new Audio(dataUrl).play()` in the browser. If a new response arrives before the current audio finishes, the previous `HTMLAudioElement` is paused and discarded.

**Browser constraint:** Web Speech API requires Chrome or Edge. TTS playback requires no special permissions (standard `<audio>` element behaviour).

---

## 4. Frontend Architecture

### Component and hook structure

The frontend is organised into four layers. `VideoChat.tsx` acts as a thin coordinator (~220 lines) that wires them together; no business logic lives in it.

| Layer | File | Responsibility |
|---|---|---|
| Coordinator | `components/VideoChat.tsx` | Wires hooks, owns media stream and WS message handler |
| Hook | `hooks/useWebSocket.ts` | WebSocket connect / disconnect / send lifecycle |
| Hook | `hooks/useSpeechRecognition.ts` | Web Speech API, 600 ms debounce, TTS mic-mute guard |
| Hook | `hooks/useTtsPlayback.ts` | Audio element lifecycle, fires before/after callbacks |
| Hook | `hooks/useHealthPoll.ts` | Fetches `/health` every 30 s |
| Component | `components/ChatThread.tsx` | Chat messages, interim transcript, scroll-to-bottom |
| Component | `components/HealthBadges.tsx` | Health badge rendering |
| Component | `components/ObservabilityDashboard.tsx` | Latency table + recent error list |
| Types | `types/index.ts` | All shared TypeScript types |
| Utils | `utils/latency.ts` | `latencyColor`, `fmtMs`, ring-buffer constants |

**Start/Stop flow:**

```
Start clicked
  → getUserMedia({ video, audio })
  → attach stream to <video> element
  → wsHook.connect(url, handlers)
  → onOpen: recognition.startListening()

Stop clicked / component unmount
  → recognition.teardown()       ← clears debounce + stops recognition
  → tts.stop()                   ← pauses in-flight audio
  → mediaStream.getTracks().forEach(stop)
  → wsHook.disconnect(1000)
```

**TTS ↔ speech recognition coordination:**

A `isTtsSpeakingRef` boolean ref in `VideoChat` bridges the two hooks:
- `useTtsPlayback.onBeforePlay` sets it `true` and calls `recognition.pauseListening()` — stops the mic before audio plays.
- `useSpeechRecognition.onend` checks it before auto-restarting — prevents the mic hearing the speaker output and creating a feedback loop.
- `useTtsPlayback.onAfterPlay` sets it `false` and calls `recognition.resumeListening()` — restores the mic after audio finishes.

**Chat state management:**

Each turn produces two entries in `chat: ChatMessage[]`:
1. **User message** — added immediately in `sendTurn()` when the user stops speaking.
2. **Assistant message** — added in `ws.onmessage` when the backend responds.

**Observability dashboard:**

The `latencies` object returned in every WebSocket response is appended to a `latencyHistory` ring-buffer (max 10 entries). Each entry captures `{ turnIndex, time, vision_ms, tts_ms, total_ms }`. Values are rendered in a table with colour coding:

| Threshold | Colour |
|---|---|
| < 2 s | Green |
| 2–4 s | Amber |
| ≥ 4 s | Red |

A second ring-buffer (`recentErrors`, max 5) captures `{ step, message, time }` for every turn that returned an `error` field. Both panels are hidden by default and toggled by a **Dashboard** button in the controls bar.

**Video frame capture:**

An off-screen `<canvas>` element captures the current `<video>` frame at the moment `sendTurn()` is called. The frame is encoded as `image/jpeg` at 70% quality (~15–25 KB per frame).

---

## 5. Data Model & Storage

### Conversation turn structure

Every processed turn produces a `ConversationTurn`:

```python
ConversationTurn(
    id: str,                    # UUID (also used as correlation ID in logs)
    transcript: Optional[str],  # What the user said
    assistant_response: Optional[str],  # What the model answered
    latencies: TurnLatencies(
        transcription_ms: Optional[float],
        vision_ms: Optional[float],
        tts_ms: Optional[float],    # ← added in Tier 2
        total_ms: Optional[float],  # includes TTS when enabled
    ),
    error: Optional[PipelineError(
        step: PipelineStep,     # which step failed
        message: str,
    )],
)
```

Visual context is implicit in the flow: the JPEG frame is passed directly to GPT-4o-mini per turn and is not stored — the model's response is the only artefact retained.

### Storage: SQLite via SQLAlchemy ORM

`SqliteConversationRepository` persists every turn to `backend/conversations.db` using a `TurnRecord` ORM model:

```python
class TurnRecord(Base):
    __tablename__ = "turns"
    id               = Column(String, primary_key=True)
    conversation_id  = Column(String, index=True)   # = WebSocket session_id
    transcript       = Column(Text)
    assistant_response = Column(Text)
    transcription_ms = Column(Float)
    vision_ms        = Column(Float)
    tts_ms           = Column(Float)
    total_ms         = Column(Float)
    error_step       = Column(String)
    error_message    = Column(Text)
    created_at       = Column(DateTime)
```

The database is created automatically on backend startup via `init_db()` (called in `dependencies.py`). `*.db` files are listed in `.gitignore`.

**Session identity:** Every WebSocket connection is assigned a UUID `session_id`. This same value is used as `conversation_id` for all turns in that session. As a result, `SqliteConversationRepository.list_turns(session_id)` returns the complete history for that session, enabling the memory injection in `services/vision.py`.

**Repository pattern:** Both `InMemoryConversationRepository` and `SqliteConversationRepository` implement the `ConversationRepository` ABC (`append_turn` / `list_turns`). Swapping storage backends requires no changes to the pipeline.

**Thread safety:** Each `list_turns` / `append_turn` call acquires and releases a SQLAlchemy session via a `@contextmanager` (`get_db_session`). SQLite's WAL mode is not explicitly configured, but SQLAlchemy's `check_same_thread=False` allows the session factory to be used from FastAPI's thread pool.

**Scaling path:**

| Concern | Resolution path |
|---|---|
| Multiple concurrent sessions | Already supported — turns are keyed by `conversation_id` |
| High write volume | Swap `SqliteConversationRepository` for `PostgresConversationRepository` (same ABC, change engine URL) |
| Long session history | History is already capped to `_MAX_HISTORY_TURNS` in the vision call |
| Image retention | Not stored (by design); add S3 upload in the pipeline if retrieval is needed |

---

## 6. Observability & Production Readiness

### Structured logging

Every log line is emitted as JSON with consistent fields:

```json
{
  "level": "INFO",
  "message": "Vision call finished",
  "logger": "services.vision",
  "time": "2026-03-10 20:03:44,810",
  "event": "vision_complete",
  "latency_ms": 2237.8,
  "session_id": "5a2c88ea-...",
  "history_turns": 3
}
```

Key fields:
- `event` — machine-readable event type (`pipeline_start`, `transcription_complete`, `vision_error`, `ws_connect`, `ws_disconnect`, etc.)
- `latency_ms` — time in milliseconds for that specific step
- `session_id` — stamped on every record via a `logging.Filter`, making it trivial to extract all logs for one conversation
- `correlation_id` — per-turn UUID linking the pipeline start and finish entries
- `history_turns` — number of prior turns injected into the vision prompt (visible in `vision_start` events)

**Per-session log files:**

Each WebSocket conversation gets its own log file: `backend/logs/session_YYYYMMDD_HHMMSS_<8chars>.log`. The file opens when the user clicks *Start Conversation* and closes when they click *Stop* or disconnect.

**Health endpoint:**

`GET /health` reports each pipeline component separately:

```json
{
  "status": "ok",
  "components": {
    "transcription": { "status": "ok", "detail": "configured (model: whisper-1)" },
    "vision":        { "status": "ok", "detail": "configured (model: gpt-4o-mini)" }
  }
}
```

Returns `200` when all components are `ok`, `503` otherwise.

**Frontend observability dashboard (Tier 2):**

The `latencies` field returned in every WebSocket response feeds a live dashboard panel in the UI:
- A 10-turn ring buffer displays per-step latency (`vision`, `tts`, `total`) colour-coded by performance threshold. Transcription is omitted because the primary path uses browser-side Web Speech API (zero backend latency).
- A 5-error ring buffer shows the step, message, and wall-clock time for recent failures.

This gives a developer or demo operator an at-a-glance view of pipeline performance without opening log files.

**SLA metrics to track in production:**

| Metric | Why |
|---|---|
| `p50 / p95 / p99 vision_ms` | Tracks GPT-4o-mini latency variance; p99 spikes indicate throttling |
| `p50 / p95 tts_ms` | TTS is sequential after vision; separate tracking isolates TTS degradation |
| `p50 / p95 total_ms` | End-to-end turn latency — the number the user experiences |
| `transcription_error rate` | Audio quality / browser compatibility issues |
| `vision_error rate` | API quota, network, or model availability issues |
| `ws_connect` / `ws_disconnect` count | Active session volume |
| Ratio of turns with `error` field set | Overall pipeline reliability |
| Turns per session (avg `history_turns`) | Memory depth distribution — useful for context window planning |

---

## 7. What Would I Improve with Two More Weeks

**1. Streaming GPT-4o-mini responses (Tier 3)**

Currently `vision_answer()` blocks until the full response is generated, then sends it in one WebSocket message. Switching to `client.chat.completions.create(stream=True)` and forwarding each delta token to the frontend would make responses feel instant — the user sees the first word in ~300 ms instead of waiting 2+ seconds for the complete answer. TTS would be triggered once the full text is available (or split into sentence-level chunks for lower latency).

**2. Streaming TTS (Tier 3)**

The current TTS path calls `audio.speech.create()` and waits for the full MP3 before sending. The OpenAI TTS API supports streaming responses. Combining streamed text completion with sentence-boundary detection and per-sentence TTS requests would reduce time-to-first-audio from ~1–2 s to ~300 ms.

**3. Replace `_probe()` health check with a real lightweight API call**

Currently the health check only verifies the API key is configured — it does not confirm OpenAI is actually reachable. A single `client.models.retrieve("gpt-4o-mini")` call on a background thread (cached for 60 s) would provide true reachability without hitting the models list pagination issue that existed previously. A `tts` component should also be added to the health response.

**4. Handle WebSocket reconnection gracefully**

If the backend restarts mid-conversation (e.g., `uvicorn --reload` after a code change), the frontend receives a `1012 Service Restart` close code and shows an error. An exponential-backoff reconnect with session restoration (passing the old `session_id` in the connection URL) would restore conversation memory and make development significantly smoother.

**5. Frame compression and rate limiting**

Each JPEG frame is ~15–25 KB. If a user speaks in rapid short sentences, frames are sent at a high rate. Adding a maximum-one-frame-in-flight queue and reducing JPEG quality to 50% for slower connections would reduce WebSocket pressure without perceptible quality loss.

**6. Multi-tenancy and session management**

The current design is single-user per server process. Adding a `conversation_id` query parameter to the WebSocket URL and validating it against an auth token would enable multiple named sessions per user and cross-device session continuity.
