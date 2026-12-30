import type { AccessMechanism, DataSpaceProfile } from "../api/types";

/** The mechanism the provider stated, or the only one the profile permits (P28). */
export function mechanismOf(profile: DataSpaceProfile, provider: { accessMechanism?: AccessMechanism }): AccessMechanism | undefined {
  const { mechanisms } = profile.accessAuthorization;
  if (provider.accessMechanism && mechanisms.includes(provider.accessMechanism)) return provider.accessMechanism;
  return mechanisms.length === 1 ? mechanisms[0] : undefined;
}
