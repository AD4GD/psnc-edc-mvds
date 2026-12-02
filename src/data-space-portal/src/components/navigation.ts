import type { DataSpaceProfile, Session } from "../api/types";
import type { MockUser, MockUserGroup } from "../mock/users";

export interface NavItem {
  to: string;
  label: string;
  end?: boolean;
}

export interface NavSection {
  title?: string;
  items: NavItem[];
}

export function navFor(session: Session | null, profile: DataSpaceProfile): NavSection[] {
  const sections: NavSection[] = [
    {
      items: [
        { to: "/", label: "Home", end: true },
        { to: "/directory", label: "Participant directory" },
        { to: "/trusted-issuers", label: "Trusted issuers" },
        { to: "/rules", label: "Data space rules" },
        ...(session ? [] : [{ to: "/apply", label: "Apply to join" }]),
      ],
    },
  ];
  const roles = session?.roles ?? [];
  if (roles.includes("applicant")) {
    sections.push({ title: "Applicant", items: [{ to: "/application", label: "Your application" }] });
  }
  if (roles.includes("participant")) {
    sections.push({
      title: "Participant",
      items: [
        { to: "/participant", label: "Overview", end: true },
        { to: "/participant/credentials", label: "Credentials" },
        { to: "/participant/data", label: "Registered data" },
        { to: "/participant/connector", label: "Connector" },
        ...(profile.delegation.enabled ? [{ to: "/participant/delegations", label: "Delegations" }] : []),
        { to: "/participant/incidents", label: "Security incidents" },
        { to: "/participant/withdrawal", label: "Withdrawal" },
      ],
    });
  }
  if (roles.includes("community")) {
    sections.push({
      title: "Community",
      items: [
        { to: "/community/members", label: "Members" },
        { to: "/community/interface", label: "Platform interface" },
      ],
    });
  }
  if (roles.includes("issuer")) {
    sections.push({
      title: "Issuer",
      items: [
        { to: "/issuer/verification", label: "Verification" },
        { to: "/issuer/issuance", label: "Issuance" },
        { to: "/issuer/requests", label: "Requests" },
        { to: "/issuer/credentials", label: "Issued credentials" },
        { to: "/issuer/status-lists", label: "Status lists" },
      ],
    });
  }
  if (roles.includes("governingAuthority")) {
    sections.push(
      {
        title: "Governing authority",
        items: [
          { to: "/authority", label: "Overview", end: true },
          { to: "/authority/applications", label: "Applications" },
          { to: "/authority/participants", label: "Participants" },
          { to: "/authority/appeals", label: "Appeals" },
          { to: "/authority/incidents", label: "Incidents" },
        ],
      },
      {
        title: "Trust and appointments",
        items: [
          { to: "/authority/appointments", label: "Appointments" },
          { to: "/authority/trusted-issuers", label: "Trusted issuer list" },
          { to: "/authority/block-list", label: "Block list" },
          { to: "/authority/recognised-data-spaces", label: "Recognised data spaces" },
        ],
      },
    );
  }
  return sections;
}

export function landingFor(session: Session | null): string {
  if (!session) return "/";
  if (session.roles.includes("governingAuthority")) return "/authority";
  if (session.roles.includes("issuer")) return "/issuer/verification";
  if (session.roles.includes("participant")) return "/participant";
  if (session.roles.includes("applicant")) return "/application";
  return "/";
}

const GROUPS: MockUserGroup[] = ["Public", "Governing authority", "Issuer", "Participants", "Applicants"];

export function groupUsers(users: MockUser[]): [MockUserGroup, MockUser[]][] {
  return GROUPS.map((g) => [g, users.filter((u) => u.group === g)] as [MockUserGroup, MockUser[]]).filter(([, list]) => list.length > 0);
}
