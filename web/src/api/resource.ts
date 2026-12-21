import { useEffect, useRef, useState } from "react";
import { errorMessage } from "./client";

export type Resource<T> = {
  data: T | undefined;
  loading: boolean;
  error: string | null;
  stale: boolean;
  refresh: () => void;
};
type Snapshot<T> = {
  key: string;
  data: T | undefined;
  loading: boolean;
  error: string | null;
};
export function useResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  key: string,
  pollMs = 0,
  paused = false,
): Resource<T> {
  const [snapshot, setSnapshot] = useState<Snapshot<T>>({
    key,
    data: undefined,
    loading: true,
    error: null,
  });
  const [refreshToken, setRefreshToken] = useState(0);
  const loadRef = useRef(load);
  const previous = useRef<{ key: string; refresh: number } | undefined>(
    undefined,
  );
  useEffect(() => {
    loadRef.current = load;
  }, [load]);
  useEffect(() => {
    let active = true;
    let controller: AbortController | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let backoff = pollMs;
    const changed = previous.current?.key !== key;
    const manual = previous.current?.refresh !== refreshToken;
    previous.current = { key, refresh: refreshToken };
    setSnapshot((current) =>
      current.key === key
        ? { ...current, loading: current.data === undefined }
        : { key, data: undefined, loading: true, error: null },
    );
    function schedule() {
      if (active && pollMs > 0 && !paused)
        timer = setTimeout(() => {
          if (document.visibilityState === "visible") void run();
          else schedule();
        }, backoff);
    }
    async function run() {
      if (!active) return;
      clearTimeout(timer);
      controller?.abort();
      const current = new AbortController();
      controller = current;
      try {
        const value = await loadRef.current(current.signal);
        if (active && !current.signal.aborted) {
          setSnapshot({ key, data: value, loading: false, error: null });
          backoff = pollMs;
        }
      } catch (error) {
        if (active && !current.signal.aborted) {
          setSnapshot((existing) => ({
            key,
            data: existing.key === key ? existing.data : undefined,
            loading: false,
            error: errorMessage(error),
          }));
          backoff = Math.min(30000, Math.max(backoff, 2000) * 2);
        }
      } finally {
        if (active && !current.signal.aborted) schedule();
      }
    }
    function visible() {
      if (document.visibilityState === "visible" && !paused && pollMs > 0)
        void run();
    }
    document.addEventListener("visibilitychange", visible);
    if (!paused || changed || manual) void run();
    return () => {
      active = false;
      controller?.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [key, pollMs, paused, refreshToken]);
  const current =
    snapshot.key === key
      ? snapshot
      : { key, data: undefined, loading: true, error: null };
  return {
    ...current,
    stale: !!current.error && current.data !== undefined,
    refresh: () => setRefreshToken((value) => value + 1),
  };
}
