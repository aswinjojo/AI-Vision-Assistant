import { useCallback, useRef, useState } from "react";
import {
  SpeechRecognitionCtor,
  SpeechRecognitionErrorEventLike,
  SpeechRecognitionEventLike,
  SpeechRecognitionLike,
} from "../types";

interface Params {
  /** Called with the accumulated final text when the 600 ms debounce fires. */
  onFinalTranscript: (text: string) => void;
  /** Called when the recognition API emits an error. */
  onError: (message: string) => void;
  /**
   * Returns true while TTS audio is playing. When true, recognition.onend will
   * NOT restart — this is the mic-mute guard that prevents the feedback loop.
   */
  getMuted: () => boolean;
  /** Returns true when the WebSocket is still open (guards onend auto-restart). */
  isWsOpen: () => boolean;
}

export interface UseSpeechRecognitionReturn {
  interimTranscript: string;
  /** Create a new recognition instance and start listening. Call once on conversation start. */
  startListening: () => void;
  /**
   * Flush the debounce buffer + soft-stop recognition (keeps the instance alive
   * so resumeListening can restart it). Used before TTS playback.
   */
  pauseListening: () => void;
  /** Re-call start() on the existing instance. Used after TTS playback ends. */
  resumeListening: () => void;
  /** Full teardown — clear all handlers, null out the instance. Used in cleanupLocalMedia. */
  teardown: () => void;
}

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const anyWin = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return anyWin.SpeechRecognition || anyWin.webkitSpeechRecognition || null;
}

export function useSpeechRecognition(params: Params): UseSpeechRecognitionReturn {
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTranscriptRef = useRef<string>("");
  const sendDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [interimTranscript, setInterimTranscript] = useState<string>("");

  // Keep callback refs up-to-date on every render so closures inside the
  // recognition event handlers always call the latest version.
  const onFinalTranscriptRef = useRef(params.onFinalTranscript);
  const onErrorRef = useRef(params.onError);
  const getMutedRef = useRef(params.getMuted);
  const isWsOpenRef = useRef(params.isWsOpen);
  onFinalTranscriptRef.current = params.onFinalTranscript;
  onErrorRef.current = params.onError;
  getMutedRef.current = params.getMuted;
  isWsOpenRef.current = params.isWsOpen;

  const pauseListening = useCallback(() => {
    if (sendDebounceRef.current) {
      clearTimeout(sendDebounceRef.current);
      sendDebounceRef.current = null;
    }
    finalTranscriptRef.current = "";
    setInterimTranscript("");
    try {
      recognitionRef.current?.stop();
    } catch {
      // ignore
    }
  }, []);

  const resumeListening = useCallback(() => {
    try {
      recognitionRef.current?.start();
    } catch {
      // ignore if already running
    }
  }, []);

  const teardown = useCallback(() => {
    if (sendDebounceRef.current) {
      clearTimeout(sendDebounceRef.current);
      sendDebounceRef.current = null;
    }
    finalTranscriptRef.current = "";
    setInterimTranscript("");

    if (recognitionRef.current) {
      try {
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.onend = null;
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
  }, []);

  const startListening = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      throw new Error(
        "Speech recognition is not supported in this browser. Try Chrome or Edge."
      );
    }

    const recognition = new Ctor();
    recognitionRef.current = recognition;

    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";

    finalTranscriptRef.current = "";

    recognition.onresult = (event: SpeechRecognitionEventLike) => {
      let interimText = "";

      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const text = res[0]?.transcript || "";

        if (res.isFinal) {
          finalTranscriptRef.current = (finalTranscriptRef.current + " " + text).trim();

          if (sendDebounceRef.current) clearTimeout(sendDebounceRef.current);
          sendDebounceRef.current = setTimeout(() => {
            sendDebounceRef.current = null;
            const accumulated = finalTranscriptRef.current.trim();
            finalTranscriptRef.current = "";
            setInterimTranscript("");
            if (accumulated) {
              onFinalTranscriptRef.current(accumulated);
            }
          }, 600);
        } else {
          interimText += text;
        }
      }

      setInterimTranscript(interimText);
    };

    recognition.onerror = (e: SpeechRecognitionErrorEventLike) => {
      console.error("Speech recognition error", e);
      onErrorRef.current(`Speech recognition error: ${e.error}`);
    };

    recognition.onend = () => {
      setInterimTranscript("");
      // Do NOT restart while TTS is speaking — that's what causes the feedback loop.
      if (!getMutedRef.current() && isWsOpenRef.current()) {
        try {
          recognition.start();
        } catch {
          // ignore if already started
        }
      }
    };

    recognition.start();
  }, []);

  return { interimTranscript, startListening, pauseListening, resumeListening, teardown };
}
