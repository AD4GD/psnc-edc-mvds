import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub } from "../../api/apiContext";
import type { ApplicantData, ApplicationReceipt, AppointedRole, EntityType, LegalIdentifierType } from "../../api/types";
import { useAuth } from "../../auth/authContext";
import { ASSURANCE_EVIDENCE, CHECK_LABELS, EU_COUNTRIES, countryName, roleLabel } from "../../components/format";
import { Badge, Card, ErrorText, Field, Notice, PageHeader, Radio } from "../../components/ui";
import { requiredAssurance } from "../../profile/assurance";
import { useProfile } from "../../profile/profileContext";

const APPOINTED_ROLES: AppointedRole[] = ["issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration"];

export function ApplyPage() {
  const profile = useProfile();
  const hub = useHub();
  const { session } = useAuth();
  const action = useAction();
  const [receipt, setReceipt] = useState<ApplicationReceipt | null>(null);

  const directNaturalPersons = profile.naturalPersons.admitted && !profile.naturalPersons.onlyThroughCommunity;
  const [entityType, setEntityType] = useState<EntityType>("legalEntity");
  const identifierOptions = entityType === "naturalPerson" ? profile.acceptedIdentifiers.naturalPerson : profile.acceptedIdentifiers.legalEntity;
  const [identifierType, setIdentifierType] = useState<LegalIdentifierType>(identifierOptions[0]?.type ?? "vat");
  const [form, setForm] = useState({
    legalName: "",
    identifierValue: "",
    country: "",
    website: "",
    publicAdministration: false,
    contactName: "",
    contactPosition: "",
    contactEmail: "",
    contactPhone: "",
  });
  const [roles, setRoles] = useState<AppointedRole[]>([]);
  const [declaration, setDeclaration] = useState(false);

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const option = identifierOptions.find((o) => o.type === identifierType) ?? identifierOptions[0];
  const availableRoles = APPOINTED_ROLES.filter((r) => r !== "communityRegistration" || profile.communityRegistration.enabled);
  const level = requiredAssurance(profile, { entityType, publicAdministration: form.publicAdministration, requestedRoles: ["participant", ...roles] });

  if (session) {
    return (
      <div className="page">
        <PageHeader title="Apply to join" />
        <Notice title="You are signed in">
          Applications are submitted by organisations that are not yet participants.{" "}
          {session.roles.includes("applicant") && <Link to="/application">Follow your application</Link>}
        </Notice>
      </div>
    );
  }

  if (receipt) {
    return (
      <div className="page">
        <PageHeader title="Application submitted" section="3.3" />
        <Card tone="success" title={`Reference ${receipt.reference}`}>
          <p>
            We have sent a confirmation link to <strong>{receipt.email}</strong>. Confirming the address shows that you control an email address in the
            applicant's domain and creates your account in the portal.
          </p>
          <p>After confirming, sign in to accept the accession agreement and follow the review of the application.</p>
          {receipt.confirmationLink && (
            <Notice tone="warning" title="Mock data">
              No email is sent. <Link to={receipt.confirmationLink}>Open the confirmation link</Link>
            </Notice>
          )}
        </Card>
      </div>
    );
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const applicant: ApplicantData = {
      entityType,
      legalName: form.legalName.trim(),
      legalIdentifier: { type: option?.type ?? identifierType, value: form.identifierValue.trim(), register: option?.register },
      country: form.country,
      contact: {
        name: form.contactName.trim(),
        email: form.contactEmail.trim(),
        position: form.contactPosition.trim() || undefined,
        phone: form.contactPhone.trim() || undefined,
      },
      requestedRoles: ["participant", ...roles],
      publicAdministration: entityType === "legalEntity" && form.publicAdministration,
      website: form.website.trim() || undefined,
      representativeDeclaration: declaration,
    };
    void action.run(async () => setReceipt(await hub.submitApplication({ applicant })));
  };

  return (
    <div className="page">
      <PageHeader
        title="Apply to join"
        subtitle={`The first step of the onboarding procedure of ${profile.dataSpace.name}. The issuer verifies the data you enter before the admission function decides.`}
        section="3.1, 3.3"
      />

      <p style={{ maxWidth: "82ch" }}>
        {profile.eligibility && <>Who may apply: {profile.eligibility} </>}
        {profile.naturalPersons.admitted &&
          profile.naturalPersons.onlyThroughCommunity &&
          `${profile.naturalPersons.description} They join through the platform of their community, such as a data sharing initiative, and do not apply here.`}
      </p>

      <form className="ptf-form" onSubmit={submit}>
        {directNaturalPersons && (
          <Card title="Applicant">
            <div className="ptf-radio-group">
              <Radio
                name="entityType"
                checked={entityType === "legalEntity"}
                onChange={() => {
                  setEntityType("legalEntity");
                  setIdentifierType(profile.acceptedIdentifiers.legalEntity[0]?.type ?? "vat");
                }}
                label="Legal entity"
                hint="A company, public body, association or research organisation."
              />
              <Radio
                name="entityType"
                checked={entityType === "naturalPerson"}
                onChange={() => {
                  setEntityType("naturalPerson");
                  setIdentifierType(profile.acceptedIdentifiers.naturalPerson[0]?.type ?? "nationalRegister");
                }}
                label="Natural person"
                hint={profile.naturalPersons.description}
              />
            </div>
          </Card>
        )}

        <Card title={entityType === "naturalPerson" ? "Registered activity" : "Organisation"}>
          <div className="ptf-form-grid">
            <Field label={entityType === "naturalPerson" ? "Name of the registered activity" : "Registered legal name"} hint={entityType === "naturalPerson" ? "Only the data that identifies the economic activity is published." : undefined}>
              <input required value={form.legalName} onChange={set("legalName")} />
            </Field>
            <Field label="Country of registration">
              <select required value={form.country} onChange={set("country")}>
                <option value="">Select…</option>
                {EU_COUNTRIES.map((c) => (
                  <option key={c} value={c}>
                    {countryName(c)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Legal identifier" hint="Accepted identifiers are set by the profile.">
              <select value={option?.type} onChange={(e) => setIdentifierType(e.target.value as LegalIdentifierType)}>
                {identifierOptions.map((o) => (
                  <option key={o.type + o.label} value={o.type}>
                    {o.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Identifier value" hint={option?.register ? `Looked up in: ${option.register}` : undefined}>
              <input required value={form.identifierValue} onChange={set("identifierValue")} />
            </Field>
            {entityType === "legalEntity" && (
              <Field label="Website (optional)">
                <input type="url" value={form.website} onChange={set("website")} placeholder="https://" />
              </Field>
            )}
          </div>
          {entityType === "legalEntity" && (
            <label className="ptf-check" style={{ marginTop: 14 }}>
              <input type="checkbox" checked={form.publicAdministration} onChange={(e) => setForm((f) => ({ ...f, publicAdministration: e.target.checked }))} />
              <span>The applicant is a public administration.</span>
            </label>
          )}
        </Card>

        <Card title="Contact person">
          <div className="ptf-form-grid">
            <Field label="Name">
              <input required value={form.contactName} onChange={set("contactName")} />
            </Field>
            <Field label="Position (optional)">
              <input value={form.contactPosition} onChange={set("contactPosition")} />
            </Field>
            <Field label="Email" hint="Use an address in the applicant's own domain.">
              <input required type="email" value={form.contactEmail} onChange={set("contactEmail")} />
            </Field>
            <Field label="Phone (optional)">
              <input type="tel" value={form.contactPhone} onChange={set("contactPhone")} />
            </Field>
          </div>
        </Card>

        <Card title="Requested roles">
          <p>Every applicant becomes a participant. The roles below hold positions of trust and require a written appointment by the governing authority after admission.</p>
          <div className="ptf-stack">
            <label className="ptf-check">
              <input type="checkbox" checked disabled />
              <span>Participant</span>
            </label>
            {availableRoles.map((r) => (
              <label key={r} className="ptf-check">
                <input type="checkbox" checked={roles.includes(r)} onChange={(e) => setRoles((rs) => (e.target.checked ? [...rs, r] : rs.filter((x) => x !== r)))} />
                <span>{roleLabel(r)}</span>
              </label>
            ))}
          </div>
        </Card>

        <Card title="Admission checks" tone={level === "substantial" ? "warning" : "info"}>
          <p>
            Required assurance level: <Badge tone={level === "substantial" ? "warning" : "neutral"}>{level}</Badge> (profile P6). {ASSURANCE_EVIDENCE[level]}
          </p>
          <ul className="ptf-evidence">
            {(["existence", "authorisation", "agreement", "didControl"] as const).map((c) => (
              <li key={c}>
                <span>{CHECK_LABELS[c].title}:</span> {CHECK_LABELS[c].evidence}
              </li>
            ))}
          </ul>
          <label className="ptf-check" style={{ marginTop: 14 }}>
            <input type="checkbox" checked={declaration} onChange={(e) => setDeclaration(e.target.checked)} />
            <span>I declare that I am authorised to act for the applicant and to submit this application on its behalf.</span>
          </label>
        </Card>

        <ErrorText error={action.error} />
        <div className="ptf-actions">
          <button className="btn btn-primary" type="submit" disabled={action.busy || !declaration}>
            {action.busy ? "Submitting…" : "Submit the application"}
          </button>
        </div>
      </form>
    </div>
  );
}
