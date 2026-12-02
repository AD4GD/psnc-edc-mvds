import { useCallback, useLayoutEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import type { MockHub } from "../mock/MockHub";
import { mockUsers } from "../mock/users";
import { AuthContext, MockContext, type AuthState, type MockControls } from "./authContext";

const USER_KEY = "ptf-portal-mock-user-v1";

function storedUser(): string {
  try {
    return localStorage.getItem(USER_KEY) ?? "visitor";
  } catch {
    return "visitor";
  }
}

function storeUser(id: string): void {
  try {
    localStorage.setItem(USER_KEY, id);
  } catch {
    // storage unavailable: the choice lasts until reload
  }
}

/** Replaces Keycloak with a user switcher over the users the mock data defines. */
export function MockAuthProvider({ hub, children }: { hub: MockHub; children: ReactNode }) {
  const navigate = useNavigate();
  const snapshot = useSyncExternalStore(
    useCallback((listener: () => void) => hub.subscribe(listener), [hub]),
    () => hub.snapshot(),
  );
  const [userId, setUserId] = useState(storedUser);

  const { overrides } = snapshot;
  const users = useMemo(() => mockUsers(snapshot.state, snapshot.profile), [snapshot]);
  const user = users.find((u) => u.id === userId) ?? users[0];
  const session = user.session;

  // Layout effects run before the children's data effects, so every query sees this session.
  useLayoutEffect(() => {
    hub.setSession(session);
  }, [hub, session]);

  const switchTo = useCallback((id: string) => {
    storeUser(id);
    setUserId(id);
  }, []);

  const auth = useMemo<AuthState>(
    () => ({
      ready: true,
      session,
      signIn: () => navigate("/sign-in"),
      signOut: () => {
        switchTo("visitor");
        navigate("/");
      },
    }),
    [session, navigate, switchTo],
  );

  const controls = useMemo<MockControls>(
    () => ({
      users,
      currentUserId: user.id,
      switchTo,
      overrides,
      setOverrides: (o) => hub.setOverrides(o),
      reset: () => {
        hub.reset();
        switchTo("visitor");
        navigate("/");
      },
      simulateCommunityRegistration: async () => {
        const communityId = hub.communityForSimulation();
        if (!communityId) throw new Error("No community is appointed to register members.");
        const result = await hub.submitCommunityRegistration(communityId, hub.sampleCommunityRegistration());
        return result.registrationId;
      },
    }),
    [users, user.id, switchTo, overrides, hub, navigate],
  );

  return (
    <AuthContext.Provider value={auth}>
      <MockContext.Provider value={controls}>{children}</MockContext.Provider>
    </AuthContext.Provider>
  );
}
