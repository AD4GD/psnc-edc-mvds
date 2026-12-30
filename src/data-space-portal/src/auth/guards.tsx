import type { ReactNode } from "react";
import type { ActorRole } from "../api/types";
import { Loading, Notice } from "../components/ui";
import { useAuth } from "./authContext";

const ROLE_NAMES: Record<ActorRole, string> = {
  applicant: "applicants",
  participant: "participants",
  community: "communities appointed to register their members",
  issuer: "issuers",
  governingAuthority: "the governing authority",
};

/** Shows its children only to a signed-in user holding one of the roles. */
export function RequireRole({ roles, children }: { roles: ActorRole[]; children: ReactNode }) {
  const { ready, session, signIn } = useAuth();
  if (!ready) return <Loading />;
  if (!session) {
    return (
      <div className="page">
        <Notice title="Sign in required">
          <p>This page is available after signing in.</p>
          <button className="btn btn-primary" onClick={signIn}>
            Sign in
          </button>
        </Notice>
      </div>
    );
  }
  if (!roles.some((r) => session.roles.includes(r))) {
    return (
      <div className="page">
        <Notice tone="warning" title="Not available">
          This page is for {roles.map((r) => ROLE_NAMES[r]).join(" and ")}.
        </Notice>
      </div>
    );
  }
  return <>{children}</>;
}
