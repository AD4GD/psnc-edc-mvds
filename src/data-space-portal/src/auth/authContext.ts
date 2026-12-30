import { createContext, useContext } from "react";
import type { ActorRole, GovernanceFunction, Session } from "../api/types";
import type { ProfileOverrides } from "../mock/profile";
import type { MockUser } from "../mock/users";

export interface AuthState {
  ready: boolean;
  session: Session | null;
  signIn: () => void;
  signOut: () => void;
}

export const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an auth provider");
  return ctx;
}

export function useSession(): Session | null {
  return useAuth().session;
}

export function hasRole(session: Session | null, role: ActorRole): boolean {
  return Boolean(session?.roles.includes(role));
}

export function hasFunction(session: Session | null, fn: GovernanceFunction): boolean {
  return Boolean(session?.roles.includes("governingAuthority") && session.functions.includes(fn));
}

/** Controls of the mock toolbar; null when the portal talks to the real hub. */
export interface MockControls {
  users: MockUser[];
  currentUserId: string;
  switchTo: (userId: string) => void;
  overrides: ProfileOverrides;
  setOverrides: (overrides: ProfileOverrides) => void;
  reset: () => void;
  simulateCommunityRegistration: () => Promise<string>;
}

export const MockContext = createContext<MockControls | null>(null);

export function useMock(): MockControls | null {
  return useContext(MockContext);
}
