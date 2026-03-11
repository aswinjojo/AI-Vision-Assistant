import { useCallback, useRef } from "react";

interface Params {
  /**
   * Called just before audio playback starts.
   * Use this to set isTtsSpeaking=true and pause speech recognition.
   */
  onBeforePlay: () => void;
  /**
   * Called when audio finishes naturally, errors, or fails to play.
   * Use this to set isTtsSpeaking=false and resume speech recognition.
   */
  onAfterPlay: () => void;
}

export interface UseTtsPlaybackReturn {
  /** Play a base64 audio data URL. Cancels any currently playing audio first. */
  play: (dataUrl: string) => void;
  /** Stop any in-progress audio without firing onAfterPlay. */
  stop: () => void;
}

export function useTtsPlayback({ onBeforePlay, onAfterPlay }: Params): UseTtsPlaybackReturn {
  const audioRef = useRef<HTMLAudioElement | null>(null);

  // Keep callback refs current so closures inside play() always call the latest versions.
  const onBeforePlayRef = useRef(onBeforePlay);
  const onAfterPlayRef = useRef(onAfterPlay);
  onBeforePlayRef.current = onBeforePlay;
  onAfterPlayRef.current = onAfterPlay;

  const stop = useCallback(() => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
  }, []);

  const play = useCallback((dataUrl: string) => {
    // Cancel any in-progress audio
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }

    // Suppress recognition.onend auto-restart while audio plays, and flush
    // any buffered interim text so it isn't sent after the assistant speaks.
    onBeforePlayRef.current();

    const audioEl = new Audio(dataUrl);
    audioRef.current = audioEl;

    const handleEnd = () => {
      onAfterPlayRef.current();
    };

    audioEl.onended = handleEnd;
    // Also fire if the element errors so the mic is never left permanently muted.
    audioEl.onerror = handleEnd;

    audioEl.play().catch((err) => {
      console.warn("TTS playback failed", err);
      handleEnd();
    });
  }, []);

  return { play, stop };
}
