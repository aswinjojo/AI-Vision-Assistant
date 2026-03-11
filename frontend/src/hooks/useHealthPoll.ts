import { useEffect, useState } from "react";
import { HealthData } from "../types";

export function useHealthPoll(url: string, intervalMs = 30_000): HealthData | null {
  const [health, setHealth] = useState<HealthData | null>(null);

  useEffect(() => {
    const fetchHealth = async () => {
      try {
        const res = await fetch(url);
        const data = (await res.json()) as HealthData;
        setHealth(data);
      } catch {
        setHealth({ status: "down", components: {} });
      }
    };

    fetchHealth();
    const id = setInterval(fetchHealth, intervalMs);
    return () => clearInterval(id);
  }, [url, intervalMs]);

  return health;
}
