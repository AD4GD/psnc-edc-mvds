import type { ReactNode } from "react";
import { useQuery } from "../api/apiContext";
import { ProfileContext } from "./profileContext";

export function ProfileProvider({ children }: { children: ReactNode }) {
  const profile = useQuery((hub) => hub.getProfile(), []);

  if (!profile.data) {
    return (
      <div className="page-loading">
        {profile.error ? <div className="error-banner">The data space profile could not be loaded: {profile.error}</div> : <div className="spinner" />}
      </div>
    );
  }
  return <ProfileContext.Provider value={profile.data}>{children}</ProfileContext.Provider>;
}
