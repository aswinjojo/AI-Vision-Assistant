// ── Health ────────────────────────────────────────────────────────────────────

export type ComponentStatusValue = "ok" | "degraded" | "down";

export type HealthData = {
  status: ComponentStatusValue;
  components: Record<string, { status: ComponentStatusValue; detail?: string }>;
};

// ── Chat ──────────────────────────────────────────────────────────────────────

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

// ── Observability ─────────────────────────────────────────────────────────────

export type TurnLatencySnapshot = {
  turnIndex: number;
  time: string;
  vision_ms: number | null;
  tts_ms: number | null;
  total_ms: number | null;
};

export type RecentError = {
  step: string;
  message: string;
  time: string;
};

// ── WebSocket response envelope ───────────────────────────────────────────────

export type WsResponse = {
  turnId?: string;
  transcription?: string;
  assistant_response?: string;
  audio?: string; // data:audio/mp3;base64,…
  latencies?: {
    transcription_ms?: number | null;
    vision_ms?: number | null;
    tts_ms?: number | null;
    total_ms?: number | null;
  };
  error?: string | { step?: string; message?: string };
  detail?: string;
};

// ── Speech Recognition browser shim ──────────────────────────────────────────

export type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export type SpeechRecognitionAlternativeLike = { transcript: string };

export type SpeechRecognitionResultLike = {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
};

export type SpeechRecognitionEventLike = {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
};

export type SpeechRecognitionErrorEventLike = { error: string };

export type SpeechRecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
