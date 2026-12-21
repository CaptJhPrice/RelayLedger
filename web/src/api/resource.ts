import { useEffect, useRef, useState } from "react";
import { errorMessage } from "./client";

export type Resource<T> = {
  data: T | undefined;
  loading: boolean;
  error: string | null;
  stale: boolean;
  refresh: () => void;
};
export function useResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  key: string,
  pollMs = 0,
): Resource<T> {
  const [data, setData] = useState<T>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  }, [load]);
  useEffect(() => {
    let active = true;
    let controller: AbortController | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let backoff = pollMs;
    setData(undefined);
    setLoading(true);
    setError(null);
    async function run() {
      if (!active) return;
      controller?.abort();
      const current = new AbortController();
      controller = current;
      try {
        const value = await loadRef.current(current.signal);
        if (active && !current.signal.aborted) {
          setData(value);
          setError(null);
          backoff = pollMs;
        }
      } catch (error) {
        if (active && !current.signal.aborted) {
          setError(errorMessage(error));
          backoff = Math.min(30000, Math.max(pollMs, 2000) * 2);
        }
      } finally {
        if (active) {
          setLoading(false);
          if (pollMs > 0)
            timer = setTimeout(() => {
              if (document.visibilityState === "visible") void run();
              else schedule();
            }, backoff);
        }
      }
    }
    function schedule() {
      if (active && pollMs > 0)
        timer = setTimeout(() => {
          if (document.visibilityState === "visible") void run();
          else schedule();
        }, pollMs);
    }
    void run();
    return () => {
      active = false;
      controller?.abort();
      clearTimeout(timer);
    };
  }, [key, pollMs, refreshToken]);
  return {
    data,
    loading,
    error,
    stale: !!error && data !== undefined,
    refresh: () => setRefreshToken((value) => value + 1),
  };
}
