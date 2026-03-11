const DEFAULT_BACKEND_HOST = "127.0.0.1";
const DEFAULT_BACKEND_PORT = "8000";

const backendHost = (import.meta.env.VITE_BACKEND_HOST || DEFAULT_BACKEND_HOST).trim();
const backendPort = (import.meta.env.VITE_BACKEND_PORT || DEFAULT_BACKEND_PORT).trim();

export const BACKEND_HTTP_BASE =
  import.meta.env.VITE_BACKEND_HTTP_BASE || `http://${backendHost}:${backendPort}`;

export const BACKEND_WS_URL =
  import.meta.env.VITE_BACKEND_WS_URL || `ws://${backendHost}:${backendPort}/ws`;
