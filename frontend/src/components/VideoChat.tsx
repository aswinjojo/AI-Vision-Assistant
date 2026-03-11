import React, { useEffect, useRef, useState } from "react";
import { BACKEND_HTTP_BASE, BACKEND_WS_URL } from "../config";
import { ChatMessage, RecentError, TurnLatencySnapshot, WsResponse } from "../types";
import { MAX_ERROR_HISTORY, MAX_LATENCY_HISTORY } from "../utils/latency";
import { useHealthPoll } from "../hooks/useHealthPoll";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import { useTtsPlayback } from "../hooks/useTtsPlayback";
import { useWebSocket } from "../hooks/useWebSocket";
import { ChatThread } from "./ChatThread";
import { HealthBadges } from "./HealthBadges";
import { ObservabilityDashboard } from "./ObservabilityDashboard";

export const VideoChat: React.FC = () => {
  // ── DOM / media refs ──────────────────────────────────────────────────────
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);

  // Bridge ref between TTS and speech recognition.
  // true while the assistant's audio is playing → recognition.onend won't restart.
  const isTtsSpeakingRef = useRef<boolean>(false);

  // Monotonically increasing turn counter for the dashboard display.
  const turnCountRef = useRef<number>(0);

  // ── UI state ──────────────────────────────────────────────────────────────
  const [isConversationActive, setIsConversationActive] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [isWaitingForAssistant, setIsWaitingForAssistant] = useState(false);
  const [latencyHistory, setLatencyHistory] = useState<TurnLatencySnapshot[]>([]);
  const [recentErrors, setRecentErrors] = useState<RecentError[]>([]);
  const [showDashboard, setShowDashboard] = useState(false);

  // ── Hooks ─────────────────────────────────────────────────────────────────
  const health = useHealthPoll(`${BACKEND_HTTP_BASE}/health`);

  const ws = useWebSocket();

  const recognition = useSpeechRecognition({
    onFinalTranscript: (text) => sendTurn(text),
    onError: (msg) => setError(msg),
    getMuted: () => isTtsSpeakingRef.current,
    isWsOpen: () => ws.isOpen(),
  });

  const tts = useTtsPlayback({
    onBeforePlay: () => {
      isTtsSpeakingRef.current = true;
      recognition.pauseListening();
    },
    onAfterPlay: () => {
      isTtsSpeakingRef.current = false;
      recognition.resumeListening();
    },
  });

  // ── Helpers ───────────────────────────────────────────────────────────────

  const captureFrame = (): string | null => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return null;

    const width = video.videoWidth || 640;
    const height = video.videoHeight || 480;
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    ctx.drawImage(video, 0, 0, width, height);
    return canvas.toDataURL("image/jpeg", 0.7);
  };

  const sendTurn = (text: string) => {
    if (!ws.isOpen()) return;
    const frameDataUrl = captureFrame();
    if (!frameDataUrl) return;

    setChat((prev) => [
      ...prev,
      { id: `${Date.now()}-user`, role: "user", content: text },
    ]);
    setIsWaitingForAssistant(true);
    ws.send(JSON.stringify({ text, frame: frameDataUrl }));
  };

  const cleanupLocalMedia = () => {
    recognition.teardown();
    tts.stop();
    isTtsSpeakingRef.current = false;

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
  };

  // ── WebSocket message handler ─────────────────────────────────────────────

  const handleWsMessage = (event: MessageEvent) => {
    try {
      const data = JSON.parse(event.data as string) as WsResponse;

      setIsWaitingForAssistant(false);

      if (data.error) {
        const errMsg =
          typeof data.error === "object" && data.error?.message
            ? data.error.message
            : data.detail || String(data.error);
        const step =
          typeof data.error === "object" && data.error?.step
            ? data.error.step
            : "unknown";
        setError(
          step === "transcription"
            ? "Couldn't transcribe this clip; showing what I see."
            : errMsg
        );
        setRecentErrors((prev) => [
          ...prev.slice(-(MAX_ERROR_HISTORY - 1)),
          { step, message: errMsg, time: new Date().toLocaleTimeString() },
        ]);
        if (!data.assistant_response) return;
      }

      if (data.assistant_response) {
        setChat((prev) => [
          ...prev,
          {
            id: `${Date.now()}-assistant`,
            role: "assistant",
            content: data.assistant_response!,
          },
        ]);
      }

      if (data.audio) {
        tts.play(data.audio);
      }

      if (data.latencies) {
        turnCountRef.current += 1;
        setLatencyHistory((prev) => [
          ...prev.slice(-(MAX_LATENCY_HISTORY - 1)),
          {
            turnIndex: turnCountRef.current,
            time: new Date().toLocaleTimeString(),
            vision_ms: data.latencies?.vision_ms ?? null,
            tts_ms: data.latencies?.tts_ms ?? null,
            total_ms: data.latencies?.total_ms ?? null,
          },
        ]);
      }
    } catch (err) {
      console.error("Failed to parse WebSocket message", err);
      setIsWaitingForAssistant(false);
    }
  };

  // ── Conversation lifecycle ────────────────────────────────────────────────

  const startConversation = async () => {
    setError(null);
    setIsConnecting(true);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: true,
      });
      mediaStreamRef.current = stream;

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }

      ws.connect(BACKEND_WS_URL, {
        onOpen: () => {
          setIsConnecting(false);
          setIsConversationActive(true);
          setError(null);
          try {
            recognition.startListening();
          } catch (recorderErr) {
            const message =
              recorderErr instanceof Error
                ? recorderErr.message
                : "Could not start audio recording. Your browser may not support recording in this environment.";
            console.error("Speech recognition failed", recorderErr);
            setError(message);
            ws.disconnect(1011, "MediaRecorder failed");
            setIsConversationActive(false);
            cleanupLocalMedia();
          }
        },
        onMessage: handleWsMessage,
        onError: (event) => {
          console.error("WebSocket error", event);
          setError(`WebSocket error while connecting to ${BACKEND_WS_URL}`);
        },
        onClose: (event) => {
          console.warn("WebSocket closed", event.code, event.reason);
          setIsConnecting(false);
          setIsConversationActive(false);
          setIsWaitingForAssistant(false);

          const isIntentionalClose = event.code === 1000 || event.code === 1005;
          if (!isIntentionalClose) {
            if (event.code === 1012) {
              setError("Server restarted. Please start the conversation again.");
            } else {
              const reasonPart = event.reason ? `: ${event.reason}` : "";
              setError(
                `WebSocket closed (code ${event.code}${reasonPart}) at ${BACKEND_WS_URL}`
              );
            }
            cleanupLocalMedia();
          }
        },
      });
    } catch (err) {
      console.error(err);
      setError(`Failed to access media devices or open WebSocket at ${BACKEND_WS_URL}`);
      setIsConnecting(false);
      stopConversation();
    }
  };

  const stopConversation = () => {
    cleanupLocalMedia();
    ws.disconnect(1000, "User stopped conversation");
    setIsConversationActive(false);
    setIsConnecting(false);
    setIsWaitingForAssistant(false);
  };

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopConversation();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="video-chat">
      {/* Controls bar */}
      <div className="controls">
        <button
          type="button"
          onClick={isConversationActive ? stopConversation : startConversation}
          disabled={isConnecting}
          className="primary-button"
        >
          {isConversationActive ? "Stop Conversation" : "Start Conversation"}
        </button>
        {isConnecting && <span className="status-text">Connecting...</span>}
        {error && <span className="error-text">{error}</span>}

        <button
          type="button"
          onClick={() => setShowDashboard((v) => !v)}
          className={`dashboard-toggle${showDashboard ? " dashboard-toggle--active" : ""}`}
          title="Toggle observability dashboard"
        >
          {showDashboard ? "Hide Dashboard" : "Dashboard"}
        </button>

        <HealthBadges health={health} />
      </div>

      {/* Video + chat */}
      <div className="content">
        <div className="video-container">
          <video ref={videoRef} autoPlay muted playsInline className="video-preview" />
          <canvas ref={canvasRef} className="hidden-canvas" />
        </div>

        <ChatThread
          messages={chat}
          interimTranscript={recognition.interimTranscript}
          isWaitingForAssistant={isWaitingForAssistant}
        />
      </div>

      {/* Observability dashboard */}
      {showDashboard && (
        <ObservabilityDashboard
          latencyHistory={latencyHistory}
          recentErrors={recentErrors}
        />
      )}
    </div>
  );
};
