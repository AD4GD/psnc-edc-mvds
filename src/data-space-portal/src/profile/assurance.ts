import type { AssuranceLevel, DataSpaceProfile, EntityType, RequestedRole } from "../api/types";

/** The highest level any of the applicant's roles or categories requires (P6). */
export function requiredAssurance(
  profile: DataSpaceProfile,
  applicant: { entityType: EntityType; publicAdministration: boolean; requestedRoles: RequestedRole[] },
): AssuranceLevel {
  const subjects = new Set<string>(applicant.requestedRoles);
  subjects.add(applicant.entityType === "naturalPerson" ? "naturalPerson" : "participant");
  if (applicant.publicAdministration) subjects.add("publicAdministration");
  const substantial = profile.assuranceLevels.some((r) => subjects.has(r.appliesTo) && r.level === "substantial");
  return substantial ? "substantial" : "basic";
}
