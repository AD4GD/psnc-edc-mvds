import { createContext, useContext } from "react";
import type { DataSpaceProfile } from "../api/types";

export const ProfileContext = createContext<DataSpaceProfile | null>(null);

/** The profile of the data space (14.1); loaded once before any page renders. */
export function useProfile(): DataSpaceProfile {
  const profile = useContext(ProfileContext);
  if (!profile) throw new Error("useProfile must be used within ProfileProvider");
  return profile;
}
