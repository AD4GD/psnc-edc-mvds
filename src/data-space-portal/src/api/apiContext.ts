import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, type HubApi } from "./HubApi";

export interface ApiContextValue {
  hub: HubApi;
  /** Bumped after every change, so that mounted queries fetch again. */
  version: number;
  refresh: () => void;
}

export const ApiContext = createContext<ApiContextValue | null>(null);

function useApiContext(): ApiContextValue {
  const ctx = useContext(ApiContext);
  if (!ctx) throw new Error("useApi must be used within ApiProvider");
  return ctx;
}

export function useHub(): HubApi {
  return useApiContext().hub;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return String(err);
}

export interface QueryResult<T> {
  data: T | undefined;
  error: string | undefined;
  loading: boolean;
  reload: () => void;
}

interface Loaded<T> {
  depsKey: string;
  fullKey: string;
  data?: T;
  error?: string;
}

/** Fetches on mount, when `deps` change and after every change made through the hub. */
export function useQuery<T>(fn: (hub: HubApi) => Promise<T>, deps: readonly unknown[]): QueryResult<T> {
  const { hub, version } = useApiContext();
  const [tick, setTick] = useState(0);
  const [loaded, setLoaded] = useState<Loaded<T>>({ depsKey: "", fullKey: "" });
  const fnRef = useRef(fn);
  useEffect(() => {
    fnRef.current = fn;
  });

  const depsKey = JSON.stringify(deps);
  const fullKey = `${depsKey}#${version}#${tick}`;

  useEffect(() => {
    let cancelled = false;
    fnRef.current(hub).then(
      (data) => {
        if (!cancelled) setLoaded({ depsKey, fullKey, data });
      },
      (err) => {
        if (!cancelled) setLoaded((prev) => ({ depsKey, fullKey, data: prev.depsKey === depsKey ? prev.data : undefined, error: errorMessage(err) }));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [hub, depsKey, fullKey]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const sameDeps = loaded.depsKey === depsKey;
  return {
    data: sameDeps ? loaded.data : undefined,
    error: loaded.fullKey === fullKey ? loaded.error : undefined,
    loading: loaded.fullKey !== fullKey,
    reload,
  };
}

export interface Action {
  run: (fn: () => Promise<unknown>) => Promise<boolean>;
  busy: boolean;
  error: string | null;
  clearError: () => void;
}

/** Runs a change, keeps its error for display and refreshes every query when it succeeds. */
export function useAction(): Action {
  const { refresh } = useApiContext();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(
    async (fn: () => Promise<unknown>) => {
      setBusy(true);
      setError(null);
      try {
        await fn();
        refresh();
        return true;
      } catch (err) {
        setError(errorMessage(err));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );
  const clearError = useCallback(() => setError(null), []);
  return { run, busy, error, clearError };
}
