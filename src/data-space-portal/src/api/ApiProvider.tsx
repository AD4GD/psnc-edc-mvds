import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiContext } from "./apiContext";
import type { HubApi } from "./HubApi";

export function ApiProvider({
  hub,
  subscribe,
  children,
}: {
  hub: HubApi;
  /** Changes made outside the portal's own actions, e.g. by the mock toolbar. */
  subscribe?: (listener: () => void) => () => void;
  children: ReactNode;
}) {
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => subscribe?.(refresh), [subscribe, refresh]);

  const value = useMemo(() => ({ hub, version, refresh }), [hub, version, refresh]);
  return <ApiContext.Provider value={value}>{children}</ApiContext.Provider>;
}
