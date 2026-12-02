import Keycloak from "keycloak-js";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "../api/apiContext";
import type { AppConfig } from "../config/AppConfig";
import { AuthContext, type AuthState } from "./authContext";

/** People sign in through the identity provider of the data space; the hub tells who they are (GET /session). */
export function KeycloakAuthProvider({
  config,
  onToken,
  children,
}: {
  config: AppConfig;
  onToken: (token: string | null) => void;
  children: ReactNode;
}) {
  const [keycloak, setKeycloak] = useState<Keycloak | null>(null);
  const [authenticated, setAuthenticated] = useState(false);
  const [initialised, setInitialised] = useState(false);
  const initRef = useRef(false);

  useEffect(() => {
    if (initRef.current) return;
    initRef.current = true;
    const kc = new Keycloak({ url: config.keycloakUrl, realm: config.keycloakRealm, clientId: config.keycloakClientId });
    kc.init({ onLoad: "check-sso", pkceMethod: "S256" })
      .then((auth) => {
        onToken(auth ? (kc.token ?? null) : null);
        setKeycloak(kc);
        setAuthenticated(auth);
        setInitialised(true);
        setInterval(() => {
          kc.updateToken(30)
            .then((refreshed) => {
              if (refreshed) onToken(kc.token ?? null);
            })
            .catch(() => console.warn("Token refresh failed"));
        }, 30000);
      })
      .catch((err) => {
        console.error("Keycloak init failed:", err);
        setInitialised(true);
      });
  }, [config, onToken]);

  const session = useQuery((h) => (authenticated ? h.getSession() : Promise.resolve(null)), [authenticated]);

  const signIn = useCallback(() => keycloak?.login(), [keycloak]);
  const signOut = useCallback(() => keycloak?.logout({ redirectUri: window.location.origin }), [keycloak]);

  const value = useMemo<AuthState>(
    () => ({
      ready: initialised && (!authenticated || session.data !== undefined || session.error !== undefined),
      session: session.data ?? null,
      signIn,
      signOut,
    }),
    [initialised, authenticated, session.data, session.error, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
