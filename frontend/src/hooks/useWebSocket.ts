import { useCallback, useRef } from "react";

interface ConnectHandlers {
  onOpen?: () => void;
  onMessage?: (event: MessageEvent) => void;
  onError?: (event: Event) => void;
  onClose?: (event: CloseEvent) => void;
}

export interface UseWebSocketReturn {
  connect: (url: string, handlers: ConnectHandlers) => void;
  disconnect: (code?: number, reason?: string) => void;
  send: (data: string) => void;
  isOpen: () => boolean;
}

export function useWebSocket(): UseWebSocketReturn {
  const wsRef = useRef<WebSocket | null>(null);

  const isOpen = useCallback(
    () => wsRef.current?.readyState === WebSocket.OPEN,
    []
  );

  const send = useCallback((data: string) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(data);
    }
  }, []);

  const disconnect = useCallback((code = 1000, reason = "") => {
    if (wsRef.current) {
      wsRef.current.close(code, reason);
      wsRef.current = null;
    }
  }, []);

  const connect = useCallback((url: string, handlers: ConnectHandlers) => {
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = handlers.onOpen ?? null;
    ws.onmessage = handlers.onMessage ?? null;
    ws.onerror = handlers.onError ?? null;
    ws.onclose = handlers.onClose ?? null;
  }, []);

  return { connect, disconnect, send, isOpen };
}
