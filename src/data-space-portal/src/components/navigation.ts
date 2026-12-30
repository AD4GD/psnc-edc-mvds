import type { DataSpaceProfile, Session } from "../api/types";
import type { MockUser, MockUserGroup } from "../mock/users";

export interface NavItem {
  to: string;
  label: string;
  icon: string;
  end?: boolean;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export function catalogueOpenTo(session: Session | null, profile: DataSpaceProfile): boolean {
  return profile.catalogue.enabled && (session !== null || profile.catalogue.visibleToVisitors);
}

export function navFor(session: Session | null, profile: DataSpaceProfile): NavSection[] {
  const sections: NavSection[] = [
    {
      title: "Data space",
      items: [
        { to: "/", label: "Home", icon: "home", end: true },
        { to: "/directory", label: "Participant directory", icon: "apartment" },
        ...(catalogueOpenTo(session, profile) ? [{ to: "/catalogue", label: "Catalogue", icon: "dataset" }] : []),
        { to: "/trusted-issuers", label: "Trusted issuers", icon: "verified_user" },
        { to: "/rules", label: "Data space rules", icon: "menu_book" },
        ...(session ? [] : [{ to: "/apply", label: "Apply to join", icon: "how_to_reg" }]),
      ],
    },
  ];
  const roles = session?.roles ?? [];
  if (roles.includes("applicant")) {
    sections.push({ title: "Applicant", items: [{ to: "/application", label: "Your application", icon: "assignment" }] });
  }
  if (roles.includes("participant")) {
    sections.push({
      title: "Participant",
      items: [
        { to: "/participant", label: "Overview", icon: "dashboard", end: true },
        { to: "/participant/credentials", label: "Credentials", icon: "badge" },
        { to: "/participant/data", label: "Registered data", icon: "business" },
        { to: "/participant/connector", label: "Connector", icon: "hub" },
        ...(profile.accessAuthorization.enabled ? [{ to: "/participant/access", label: "Access requests", icon: "key" }] : []),
        ...(profile.delegation.enabled ? [{ to: "/participant/delegations", label: "Delegations", icon: "assignment_ind" }] : []),
        { to: "/participant/incidents", label: "Security incidents", icon: "report" },
      ],
    });
  }
  if (roles.includes("community")) {
    sections.push({
      title: "Community",
      items: [
        { to: "/community/members", label: "Members", icon: "groups" },
        ...(profile.accessAuthorization.enabled ? [{ to: "/community/access", label: "Access requests", icon: "key" }] : []),
        { to: "/community/interface", label: "Platform interface", icon: "api" },
      ],
    });
  }
  if (roles.includes("issuer")) {
    sections.push({
      title: "Issuer",
      items: [
        { to: "/issuer/verification", label: "Verification", icon: "fact_check" },
        { to: "/issuer/issuance", label: "Issuance", icon: "approval" },
        { to: "/issuer/requests", label: "Requests", icon: "inbox" },
        { to: "/issuer/credentials", label: "Issued credentials", icon: "card_membership" },
        { to: "/issuer/status-lists", label: "Status lists", icon: "list_alt" },
      ],
    });
  }
  if (roles.includes("governingAuthority")) {
    sections.push(
      {
        title: "Governing authority",
        items: [
          { to: "/authority", label: "Overview", icon: "dashboard", end: true },
          { to: "/authority/applications", label: "Applications", icon: "assignment" },
          { to: "/authority/participants", label: "Participants", icon: "domain" },
          { to: "/authority/appeals", label: "Appeals", icon: "gavel" },
          { to: "/authority/incidents", label: "Incidents", icon: "report" },
        ],
      },
      {
        title: "Trust and appointments",
        items: [
          { to: "/authority/appointments", label: "Appointments", icon: "manage_accounts" },
          { to: "/authority/trusted-issuers", label: "Trusted issuer list", icon: "verified_user" },
          { to: "/authority/block-list", label: "Block list", icon: "block" },
          { to: "/authority/recognised-data-spaces", label: "Recognised data spaces", icon: "public" },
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
