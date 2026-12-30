import type { DataSpaceProfile, Session } from "../api/types";
import { inEffect } from "./rules";
import type { MockState } from "./store";

export type MockUserGroup = "Public" | "Governing authority" | "Issuer" | "Participants" | "Applicants";

export interface MockUser {
  id: string;
  label: string;
  detail: string;
  group: MockUserGroup;
  session: Session | null;
}

const STAFF: MockUser[] = [
  { id: "visitor", label: "Visitor", detail: "Not signed in", group: "Public", session: null },
  {
    id: "u-admission",
    label: "Maria Jansen",
    detail: "Admission function",
    group: "Governing authority",
    session: {
      user: { id: "u-admission", name: "Maria Jansen", email: "admission@ceads.example" },
      roles: ["governingAuthority"],
      functions: ["admission"],
    },
  },
  {
    id: "u-steering",
    label: "Sofia Romano",
    detail: "Steering function",
    group: "Governing authority",
    session: {
      user: { id: "u-steering", name: "Sofia Romano", email: "steering@ceads.example" },
      roles: ["governingAuthority"],
      functions: ["steering"],
    },
  },
  {
    id: "u-issuer",
    label: "Piotr Zieliński",
    detail: "Issuer service, PCSS",
    group: "Issuer",
    session: {
      user: { id: "u-issuer", name: "Piotr Zieliński", email: "issuer-desk@pcss.example" },
      roles: ["issuer"],
      functions: [],
      issuerId: "p-pcss",
    },
  },
];

const PARTICIPANT_STAGES = new Set(["active"]);

/** Staff users plus one user per portal application whose contact confirmed its email address. */
export function mockUsers(state: MockState, profile: DataSpaceProfile): MockUser[] {
  const users = [...STAFF];
  for (const app of state.applications) {
    if (app.source.kind !== "portal" || !app.emailConfirmedAt) continue;
    const participant = app.participantId ? state.participants.find((p) => p.id === app.participantId) : undefined;
    const isParticipant = Boolean(participant && (PARTICIPANT_STAGES.has(app.stage) || participant.status !== "onboarding"));
    const community =
      isParticipant &&
      profile.communityRegistration.enabled &&
      (state.appointments.some((a) => a.participantId === participant!.id && a.role === "communityRegistration" && inEffect(a)) ||
        state.participants.some((p) => p.memberOf?.participantId === participant!.id && !["withdrawn", "excluded"].includes(p.status)));
    const status = isParticipant ? participant!.status : app.stage;
    users.push({
      id: `u-${app.id}`,
      label: app.applicant.contact.name,
      detail: `${participant?.legalName ?? app.applicant.legalName} · ${status}${community ? " · community" : ""}`,
      group: isParticipant ? "Participants" : "Applicants",
      session: {
        user: { id: `u-${app.id}`, name: app.applicant.contact.name, email: app.applicant.contact.email },
        roles: isParticipant ? (community ? ["participant", "community"] : ["participant"]) : ["applicant"],
        functions: [],
        participantId: participant?.id,
        applicationId: app.id,
        communityId: community ? participant!.id : undefined,
      },
    });
  }
  return users;
}
