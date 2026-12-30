import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, type HubApi } from "./HubApi";
import type { Page } from "./types";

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

/**
 * Fetches on mount, when `deps` change and after every change made through the hub. With
 * `keepPrevious`, the data of the previous `deps` stays until the new data arrives.
 */
export function useQuery<T>(fn: (hub: HubApi) => Promise<T>, deps: readonly unknown[], options?: { keepPrevious?: boolean }): QueryResult<T> {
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
    data: sameDeps || options?.keepPrevious ? loaded.data : undefined,
    error: loaded.fullKey === fullKey ? loaded.error : undefined,
    loading: loaded.fullKey !== fullKey,
    reload,
  };
}

export interface Range {
  offset: number;
  limit: number;
}

export interface PagedResult<T> extends QueryResult<Page<T>> {
  offset: number;
  limit: number;
  setOffset: (offset: number) => void;
}

export const PAGE_SIZE = 25;

/** One page of a list. Goes back to the first page when `deps` change, and to the last when the list shrinks below the current page. */
export function usePagedQuery<T>(fn: (hub: HubApi, range: Range) => Promise<Page<T>>, deps: readonly unknown[], limit = PAGE_SIZE): PagedResult<T> {
  const key = JSON.stringify(deps);
  const [at, setAt] = useState({ key, offset: 0 });
  const offset = at.key === key ? at.offset : 0;
  const query = useQuery((hub) => fn(hub, { offset, limit }), [key, offset, limit], { keepPrevious: true });
  const total = query.data?.total;
  if (!query.loading && total !== undefined && offset > 0 && offset >= total) {
    setAt({ key, offset: Math.max(0, Math.ceil(total / limit) - 1) * limit });
  }
  const setOffset = useCallback((next: number) => setAt({ key, offset: next }), [key]);
  return { ...query, offset, limit, setOffset };
}

export interface InfiniteResult<T> {
  items: T[];
  total: number | undefined;
  loading: boolean;
  error: string | undefined;
  hasMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

interface Accumulated<T> {
  key: string;
  items: T[];
  total?: number;
  error?: string;
}

/** A list loaded page by page as `loadMore` is called. Starts again when `deps` change and after every change made through the hub. */
export function useInfiniteQuery<T>(fn: (hub: HubApi, range: Range) => Promise<Page<T>>, deps: readonly unknown[], limit = PAGE_SIZE): InfiniteResult<T> {
  const { hub, version } = useApiContext();
  const fnRef = useRef(fn);
  useEffect(() => {
    fnRef.current = fn;
  });

  const key = `${JSON.stringify(deps)}#${version}`;
  const [loaded, setLoaded] = useState<Accumulated<T>>({ key: "", items: [] });
  const [wanted, setWanted] = useState({ key, count: limit });
  const current: Accumulated<T> = loaded.key === key ? loaded : { key, items: [] };
  const count = current.items.length;
  const complete = current.total !== undefined && count >= current.total;
  const needed = (wanted.key === key ? wanted.count : limit) > count && !complete && !current.error;

  useEffect(() => {
    if (!needed) return;
    let cancelled = false;
    fnRef.current(hub, { offset: count, limit }).then(
      (page) => {
        if (cancelled) return;
        setLoaded((prev) => {
          const items = prev.key === key ? prev.items : [];
          if (items.length !== count) return prev;
          // An empty page before the stated total means the list shrank meanwhile.
          return { key, items: [...items, ...page.items], total: page.items.length ? page.total : items.length };
        });
      },
      (err) => {
        if (!cancelled) setLoaded((prev) => ({ ...(prev.key === key ? prev : { key, items: [] }), error: errorMessage(err) }));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [hub, key, needed, count, limit]);

  const loadMore = useCallback(() => setWanted({ key, count: count + limit }), [key, count, limit]);
  const retry = useCallback(() => setLoaded((prev) => (prev.key === key ? { ...prev, error: undefined } : prev)), [key]);
  return { items: current.items, total: current.total, loading: needed, error: current.error, hasMore: !complete, loadMore, retry };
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
