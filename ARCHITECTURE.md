# Architecture Decision Document
## Conversational Vision Assistant

---

## System Architecture

```mermaid
flowchart TD
    subgraph Browser["Browser — Chrome / Edge"]
        MIC[Microphone] --> SR["Web Speech API\n(primary transcription)"]
        SR -->|"final text · 600 ms debounce"| WS_OUT[WebSocket send]
        CAM[Webcam] -->|"JPEG frame · 70% quality"| WS_OUT
        WS_IN[WebSocket receive] --> CHAT["Chat thread\nChatThread.tsx"]
        WS_IN --> AUDIO["Audio playback\nHTMLAudioElement"]
        WS_IN --> DASH["Latency dashboard\nObservabilityDashboard.tsx"]
    end

    subgraph Backend["Backend — FastAPI / Python"]
        EP["/ws WebSocket endpoint"] --> PIPE["pipeline.py\nprocess_turn_from_text()"]
        PIPE -->|list_turns| DB[("SQLite\nconversations.db")]
        DB -->|"prior turns (last 6)"| PIPE
        PIPE -->|"image + text + history"| VISION["GPT-4o-mini\nChat Completions API"]
        VISION -->|response text| PIPE
        PIPE -->|append_turn| DB
        PIPE -->|response text| TTS["OpenAI TTS\ntts-1 → MP3"]
        TTS --> EP
    end

    WS_OUT -->|"JSON { text, frame }"| EP
    EP -->|"JSON { response, audio, latencies }"| WS_IN
```

---

## 1. Streaming Architecture

**Protocol choice: WebSocket for everything.**

A single persistent WebSocket (`/ws`) carries both directions of each conversational turn. When the user finishes speaking, the browser sends one JSON message containing the transcribed text and a base64-encoded JPEG frame. The backend responds with one JSON message containing the assistant reply, base64 MP3 audio, and per-step latencies.

**Why WebSocket and not alternatives:**

| Protocol | Verdict |
|---|---|
| WebSocket ✅ | Persistent connection, sub-millisecond framing overhead, turn-based fit |
| HTTP per turn | New TCP handshake each turn adds ~100–300 ms of avoidable latency |
| WebRTC | Designed for continuous media streams and P2P; adds STUN/TURN complexity that is unnecessary when the browser already handles transcription |
| Server-Sent Events | One-directional; cannot carry frames from browser to server |

A fallback path (`{ audio: <data-url>, frame }`) uses the same socket, allowing backend Whisper transcription when the browser does not support the Web Speech API.

---

## 2. Vision API & Processing Pipeline

**Choice: OpenAI GPT-4o-mini via Chat Completions.**

- **Native multimodal input** — accepts JPEG + text in one API call; no separate embedding or preprocessing step.
- **Cost** — significantly cheaper than GPT-4o while delivering sufficient accuracy for object identification and Q&A.
- **Zero infrastructure** — no GPU, no model hosting, one HTTP call.

**Latency impact:** The GPT-4o-mini round-trip takes ~1–3 s and is the dominant cost per turn. This is masked in the UI by showing the user's message immediately on send so the chat feels active while waiting.

**Failure handling:** `services/vision.py` catches `APITimeoutError` and `APIError`, logs the step with elapsed milliseconds, and raises a typed `RuntimeError`. `pipeline.py` catches it, records `PipelineError(step=PipelineStep.VISION)`, and still returns a `ConversationTurn` so the WebSocket handler can send the error back with the step name — the frontend shows a targeted message rather than a generic failure.

**Alternatives considered:**

| Option | Trade-off |
|---|---|
| GPT-4o | Higher accuracy, 3–5× the cost |
| Google Gemini | Comparable capability, adds a second provider dependency |
| Local VLM (LLaVA) | Zero API cost, requires GPU and DevOps overhead |

---

## 3. Audio Pipeline

**Capture and transcription — two paths:**

**Primary (browser-side):** The Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) runs entirely in Chrome or Edge. Final and interim results stream in real time with zero backend transcription latency.

**End-of-speech detection:** Rather than waiting for the browser's `onend` event (which fires after a long silence window), a 600 ms debounce fires on each new *final* result. When 600 ms passes with no new final words, the accumulated text is sent immediately. This cuts perceived latency by 1–3 s compared to waiting for `onend`.

**Fallback (backend Whisper):** If a client sends raw audio bytes instead of text, `pipeline.py` routes through `services/transcription.py` → OpenAI Whisper. This keeps the backend client-agnostic.

**TTS output:** After vision returns, `services/tts.py` calls `client.audio.speech.create()` on the `tts-1` model. The MP3 is base64-encoded and included inline in the WebSocket JSON response. The browser plays it via `new Audio(dataUrl).play()`. Before playback, speech recognition is paused and its buffer is flushed to prevent the mic from picking up the speaker output and creating a feedback loop.

---

## 4. Frontend Architecture

**Structure:** `VideoChat.tsx` is a thin coordinator (~220 lines). All logic is extracted into focused, independently testable hooks.

| File | Responsibility |
|---|---|
| `hooks/useWebSocket.ts` | Connect, disconnect, send, `isOpen()` |
| `hooks/useSpeechRecognition.ts` | Web Speech API, 600 ms debounce, mic-mute guard |
| `hooks/useTtsPlayback.ts` | Audio element lifecycle, before/after play callbacks |
| `hooks/useHealthPoll.ts` | Poll `/health` every 30 s |
| `components/ChatThread.tsx` | Message list, interim transcript, scroll-to-bottom |
| `components/ObservabilityDashboard.tsx` | Per-turn latency table + recent error list |
| `components/HealthBadges.tsx` | Backend component status badges |

**Start/Stop flow:**
```
Start  → getUserMedia → attach to <video> → wsHook.connect()
         → onOpen: recognition.startListening()

Stop   → recognition.teardown() → tts.stop() → stream.stop() → ws.close(1000)
```

**Chat state:** Each turn appends two `ChatMessage` entries — the user's text immediately on send (optimistic update), then the assistant reply on WebSocket receive. The user never stares at a blank screen.

**Video feed:** An off-screen `<canvas>` draws the live `<video>` frame at the moment `sendTurn()` fires, encodes it as JPEG at 70% quality (~15–25 KB), and attaches it to the WebSocket payload.

---

## 5. Data Model & Storage

**Turn model:**
```python
ConversationTurn(
    id: str,                       # UUID — correlation ID in logs
    transcript: Optional[str],     # What the user said
    assistant_response: Optional[str],
    latencies: TurnLatencies(vision_ms, tts_ms, total_ms),
    error: Optional[PipelineError(step, message)],
)
```

Visual context is not stored separately — only the model's text response is retained. The JPEG frame is passed directly to GPT-4o-mini and discarded.

**Conversation memory:** Every turn is persisted to `conversations.db` via `SqliteConversationRepository`. Each WebSocket connection has a UUID `session_id` used as `conversation_id` for all its turns. Before calling GPT-4o-mini, `list_turns(session_id)` fetches the full session history; the last 6 turns are injected as `user` / `assistant` message pairs ahead of the current turn image. This gives the model conversational context without sending prior images (which would grow token usage quadratically).

**Scaling to hundreds of concurrent conversations:**

| Concern | Change required |
|---|---|
| Storage volume | Replace `SqliteConversationRepository` with `PostgresConversationRepository` — same ABC interface, change engine URL |
| Turn history size | Already capped at `_MAX_HISTORY_TURNS = 6`; no change needed |
| Image retention | Currently discarded by design; add S3 upload in `pipeline.py` if retrieval is required |
| Session isolation | Already keyed by `conversation_id`; concurrent sessions do not share state |

---

## 6. Observability & Production Readiness

**Structured JSON logging** on every log line:
```json
{ "level": "INFO", "event": "vision_complete", "latency_ms": 1980,
  "session_id": "562bc5ff-...", "correlation_id": "6ee029b7-...", "history_turns": 3 }
```

Key fields: `event` (machine-readable step name), `latency_ms` (per-step timing), `session_id` (all records for one conversation), `correlation_id` (links pipeline start + finish for one turn).

**Per-session log files:** Each WebSocket connection writes to `backend/logs/session_YYYYMMDD_HHMMSS_<8chars>.log`. An operator can open one file and see the complete trace for a conversation — no grep across a shared stream required.

**Identifying a failing step:** Search the session log for `"event": "pipeline_error"` — the `step` field names exactly where it broke (`transcription`, `vision`, `tts`). The `latency_ms` on that record shows whether it was a timeout (high ms) or an immediate rejection (near-zero ms).

**Health endpoint:** `GET /health` returns per-component status (`transcription`, `vision`) with detail strings. Returns HTTP 200 on healthy, 503 on any degradation. Load balancers and uptime monitors can use it without parsing body content.

**Frontend dashboard:** A toggleable panel shows the last 10 turns with `vision_ms`, `tts_ms`, and `total_ms` colour-coded green/amber/red by threshold, plus the last 5 pipeline errors. An operator can see pipeline performance live during a demo without opening log files.

**SLA metrics to track in production:**

| Metric | Why |
|---|---|
| p50 / p95 `vision_ms` | GPT-4o-mini latency variance; p99 spikes indicate throttling |
| p50 / p95 `tts_ms` | TTS degradation isolated from vision |
| p50 / p95 `total_ms` | End-to-end turn latency the user experiences |
| `vision_error` rate | API quota / network reliability |
| `ws_connect` / `ws_disconnect` count | Active session volume |
| avg `history_turns` per session | Context window depth distribution |

---

## 7. What Would I Improve with Two More Weeks

**1. Streaming GPT-4o-mini responses**
`vision_answer()` currently blocks until the full reply is generated (~1–3 s). Switching to `create(stream=True)` and forwarding each delta token over the WebSocket would deliver the first word in ~300 ms. The typing indicator disappears and text starts appearing immediately.

**2. Sentence-chunked TTS**
The current path waits for the full response text before calling TTS, adding ~300–800 ms. Detecting sentence boundaries in the streaming text and firing a TTS request per sentence would cut time-to-first-audio to under 500 ms total.

**3. WebSocket reconnect with session restoration**
A backend reload mid-conversation drops the connection and loses session context. An exponential-backoff reconnect that passes the original `session_id` in the URL query string would restore full conversation memory transparently.

**4. Real health probes**
The current health check only verifies the API key is configured — it does not confirm OpenAI is reachable. A lightweight `client.models.retrieve("gpt-4o-mini")` call (cached 60 s, run on a background thread) would provide true reachability.

**5. Cross-session memory**
History is scoped to one WebSocket connection. Persisting a named session ID in `localStorage` and loading prior turns on page reload would give continuity across browser refreshes and tab closes.
