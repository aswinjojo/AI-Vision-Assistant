export const MAX_LATENCY_HISTORY = 10;
export const MAX_ERROR_HISTORY = 5;

export function latencyColor(ms: number | null): string {
  if (ms === null) return "var(--lat-neutral)";
  if (ms < 2000) return "var(--lat-fast)";
  if (ms < 4000) return "var(--lat-medium)";
  return "var(--lat-slow)";
}

export function fmtMs(ms: number | null): string {
  if (ms === null) return "—";
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)}ms`;
}
