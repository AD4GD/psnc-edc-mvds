import { Fragment, useContext } from "react";
import { ProfileContext } from "../profile/profileContext";

// Section titles of PTF core 0.2: the PTF site derives its heading anchors from them.
const CORE_SECTIONS: Record<string, string> = {
  "1.1": "Role catalogue",
  "1.2": "Combining roles",
  "1.3": "Appointed roles",
  "1.4": "Operators and intermediaries",
  "2.1": "Governing authority",
  "2.2": "Bodies and decision rights",
  "2.3": "Participant representation",
  "2.4": "Change management of the framework",
  "3.1": "Eligibility",
  "3.2": "Admission checks",
  "3.3": "Onboarding procedure",
  "3.4": "Registration through a community",
  "3.5": "Ongoing obligations",
  "3.6": "Withdrawal and downgrade",
  "3.7": "Warnings, suspension and exclusion",
  "4.1": "Compliance checking",
  "4.2": "Frequency and responsibility",
  "4.3": "Risk assessment",
  "5.1": "Incident management",
  "5.2": "Operational change management",
  "5.3": "Reporting",
  "5.4": "Support and communication",
  "6.1": "Costs",
  "6.2": "Fees",
  "6.3": "Sustainability",
  "7.1": "Forms of federation",
  "7.2": "Recognition agreement",
  "7.3": "Members of recognised data spaces",
  "7.4": "Discovery across data spaces",
  "7.5": "Admission of members of other data spaces",
  "8.1": "Agreements",
  "8.2": "Liability",
  "8.3": "Regulatory compliance",
  "8.4": "Dispute resolution",
  "9.1": "Participant identifiers",
  "9.2": "Trust anchors",
  "9.3": "Trusted issuer list",
  "9.4": "Key management",
  "9.5": "Hosted participants",
  "10.1": "Credential catalogue",
  "10.2": "Issuers per credential",
  "10.3": "Schemas and format",
  "10.4": "Issuance and renewal",
  "10.5": "Presentation and verification",
  "10.6": "Revocation and suspension",
  "11.1": "Service catalogue",
  "11.2": "Operators and administrative access",
  "11.3": "Service levels",
  "11.4": "Continuity",
  "12.1": "Offering description and publication",
  "12.2": "Policy vocabulary",
  "12.3": "Standard policies",
  "12.4": "Agreements",
  "12.5": "Delegation",
  "12.6": "Evidence and observability",
  "12.7": "Access authorization",
  "12.8": "Delivery and services",
  "12.9": "Data of other rights holders",
  "13.1": "Required standards",
  "13.2": "Security baseline",
  "13.3": "Connector requirements",
  "14.1": "Variable and fixed parts",
  "14.2": "Profile documents",
};

const REFERENCE = /^(\d{1,2}\.\d{1,2}|P\d{1,2}|delegation module|access authorization module)$/;

/** Splits "... did:web (9.1, P24)." into the sentence and the PTF references it cites. */
function splitReferences(message: string): { text: string; references: string[] } {
  const references: string[] = [];
  const text = message.replace(/\s*\(([^()]+)\)/g, (whole, inner: string) => {
    const parts = inner.split(/,\s*/);
    if (!parts.every((p) => REFERENCE.test(p))) return whole;
    for (const p of parts) if (!references.includes(p)) references.push(p);
    return "";
  });
  return { text, references };
}

// github-slugger's rule, which the PTF site uses for heading ids.
function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s_-]/gu, "")
    .replace(/\s/g, "-");
}

function referenceLink(reference: string, base: string): { href: string; label: string } {
  if (reference === "delegation module") return { href: `${base}/modules/delegation`, label: "delegation module" };
  if (reference === "access authorization module") return { href: `${base}/modules/access-authorization`, label: "access authorization module" };
  if (reference.startsWith("P")) return { href: `${base}/core#p${reference.slice(1)}`, label: `profile parameter ${reference}` };
  const title = CORE_SECTIONS[reference];
  return title ? { href: `${base}/core#${slug(`${reference} ${title}`)}`, label: `${reference} ${title}` } : { href: `${base}/core`, label: `section ${reference}` };
}

/** A message from the hub, with the PTF references it cites turned into links to the framework. */
export function FrameworkMessage({ text: message }: { text: string }) {
  const base = useContext(ProfileContext)?.frameworkUrl?.replace(/\/$/, "");
  const { text, references } = splitReferences(message);
  if (!references.length) return <>{message}</>;
  return (
    <>
      {text}
      <span className="ptf-framework-reference">
        Requirement of the PCSS Trust Framework:{" "}
        {references.map((reference, i) => {
          const { href, label } = referenceLink(reference, base ?? "");
          return (
            <Fragment key={reference}>
              {i > 0 && ", "}
              {base ? (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {label}
                </a>
              ) : (
                label
              )}
            </Fragment>
          );
        })}
        .
      </span>
    </>
  );
}
