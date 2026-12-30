import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub } from "../../api/apiContext";
import type { ApplicantData, ApplicationReceipt, AppointedRole, EntityType, LegalIdentifierType } from "../../api/types";
import { useAuth } from "../../auth/authContext";
import { ASSURANCE_EVIDENCE, CHECK_LABELS, ENTITY_LABELS, EU_COUNTRIES, FIELD_INFO, IDENTIFIER_LABELS, countryName, identifierInfo, roleLabel } from "../../components/format";
import { Badge, Card, ErrorText, Field, Notice, PageHeader, Radio, RequiredMark } from "../../components/ui";
import { requiredAssurance } from "../../profile/assurance";
import { useProfile } from "../../profile/profileContext";

const APPOINTED_ROLES: AppointedRole[] = ["issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration"];
const STEPS = ["Organisation", "Contact person", "Roles", "Check and submit"] as const;

export function ApplyPage() {
  const profile = useProfile();
  const hub = useHub();
  const { session } = useAuth();
  const action = useAction();
  const [receipt, setReceipt] = useState<ApplicationReceipt | null>(null);
  const [step, setStep] = useState(0);
  const [reached, setReached] = useState(0);
  const [stepError, setStepError] = useState("");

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
  const publicBodiesNeedSubstantial = profile.assuranceLevels.some((r) => r.appliesTo === "publicAdministration" && r.level === "substantial");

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
        <PageHeader title="Application submitted" subtitle={`Reference ${receipt.reference}`} />
        <Card title="What happens next">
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

  const missing = (index: number): string => {
    if (index === 0 && (!form.legalName.trim() || !form.country || !form.identifierValue.trim())) return "Enter the name, the country and the legal identifier.";
    if (index === 1 && (!form.contactName.trim() || !form.contactEmail.includes("@"))) return "Enter the name and the email address of the contact person.";
    return "";
  };

  const goTo = (index: number) => {
    for (let i = 0; i < index; i++) {
      const problem = missing(i);
      if (problem) {
        setStep(i);
        setStepError(problem);
        return;
      }
    }
    setStepError("");
    setStep(index);
    setReached((r) => Math.max(r, index));
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (step < STEPS.length - 1) {
      goTo(step + 1);
      return;
    }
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

  const change = (index: number) => (
    <button type="button" className="ptf-summary-change btn-link" onClick={() => goTo(index)}>
      Change
    </button>
  );

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Apply to join"
        subtitle={`Apply to become a participant of ${profile.dataSpace.name}. The issuer verifies what you enter, and the admission function decides.`}
      />

      <div className="ptf-stepped">
        <ol className="ptf-steps-nav" aria-label="Steps">
          {STEPS.map((label, i) => (
            <li key={label} className={i === step ? "current" : i < step || i <= reached ? "done" : undefined}>
              <button type="button" disabled={i > reached} onClick={() => goTo(i)}>
                <span className="ptf-step-number">{i + 1}</span>
                {label}
              </button>
            </li>
          ))}
        </ol>

        <form onSubmit={submit}>
          <p className="ptf-step-caption">
            Step {step + 1} of {STEPS.length}
          </p>

          {step === 0 && (
            <Card title={entityType === "naturalPerson" ? "Registered activity" : "Organisation"}>
              <p>
                {profile.eligibility && <>Who may apply: {profile.eligibility} </>}
                {profile.naturalPersons.admitted &&
                  profile.naturalPersons.onlyThroughCommunity &&
                  `${profile.naturalPersons.description} They join through the platform of their community and do not apply here.`}
              </p>
              {directNaturalPersons && (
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
              )}
              <div className="ptf-form-grid ptf-form-grid-2">
                <Field
                  label={entityType === "naturalPerson" ? "Name of the registered activity" : "Registered legal name"}
                  required
                  info={
                    entityType === "naturalPerson"
                      ? "The name under which the register lists the economic activity."
                      : "The full name exactly as it appears in the official register, including the legal form."
                  }
                  hint={entityType === "naturalPerson" ? "Only the data that identifies the economic activity is published." : undefined}
                >
                  <input value={form.legalName} onChange={set("legalName")} />
                </Field>
                <Field label="Country of registration" required info="The country whose official register lists the applicant. It can differ from the countries where the applicant operates.">
                  <select value={form.country} onChange={set("country")}>
                    <option value="">Select…</option>
                    {EU_COUNTRIES.map((c) => (
                      <option key={c} value={c}>
                        {countryName(c)}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Legal identifier type" required info="The identifier under which an official register lists the applicant. The issuer looks it up to confirm that the applicant exists.">
                  <select value={option?.type} onChange={(e) => setIdentifierType(e.target.value as LegalIdentifierType)}>
                    {identifierOptions.map((o) => (
                      <option key={o.type + o.label} value={o.type}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Identifier value" required info={option && identifierInfo(option.type, option.register)} hint={option?.register ? `Looked up in: ${option.register}` : undefined}>
                  <input value={form.identifierValue} onChange={set("identifierValue")} />
                </Field>
                {entityType === "legalEntity" && (
                  <Field label="Website of the organisation" info={FIELD_INFO.website}>
                    <input type="url" value={form.website} onChange={set("website")} placeholder="https://" />
                  </Field>
                )}
              </div>
              {entityType === "legalEntity" && (
                <label className="ptf-check" style={{ marginTop: 14 }}>
                  <input type="checkbox" checked={form.publicAdministration} onChange={(e) => setForm((f) => ({ ...f, publicAdministration: e.target.checked }))} />
                  <span>
                    The applicant is a public administration.
                    <span className="ptf-radio-hint">
                      A state, regional or local authority, or a body governed by public law.
                      {publicBodiesNeedSubstantial &&
                        " Public administrations require the substantial assurance level: the accession agreement needs a qualified electronic signature, or the register must confirm the representative's authority."}
                    </span>
                  </span>
                </label>
              )}
            </Card>
          )}

          {step === 1 && (
            <Card title="Contact person">
              <p>The contact person receives the confirmation link and the account in the portal. Use an address in the applicant's own domain.</p>
              <div className="ptf-form-grid ptf-form-grid-2">
                <Field label="Name" required info={FIELD_INFO.contactName}>
                  <input value={form.contactName} onChange={set("contactName")} />
                </Field>
                <Field
                  label="Email"
                  required
                  info="The confirmation link is sent to this address, and it becomes the sign-in of the portal account. Use an address in the organisation's own domain, not a personal mailbox."
                >
                  <input type="email" value={form.contactEmail} onChange={set("contactEmail")} />
                </Field>
                <Field label="Position" info={FIELD_INFO.contactPosition}>
                  <input value={form.contactPosition} onChange={set("contactPosition")} />
                </Field>
                <Field label="Phone" info={FIELD_INFO.contactPhone}>
                  <input type="tel" value={form.contactPhone} onChange={set("contactPhone")} />
                </Field>
              </div>
            </Card>
          )}

          {step === 2 && (
            <Card title="Roles">
              <p>Every applicant becomes a participant. The roles below hold positions of trust and require a written appointment by the governing authority after admission.</p>
              <div className="ptf-stack" style={{ gap: 10 }}>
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
          )}

          {step === 3 && (
            <>
              <Card title="Your answers">
                <dl className="ptf-kv ptf-summary">
                  {(
                    [
                      ["Type", ENTITY_LABELS[entityType] + (form.publicAdministration && entityType === "legalEntity" ? ", public administration" : ""), 0],
                      ["Name", form.legalName, 0],
                      ["Country", form.country ? countryName(form.country) : "", 0],
                      ["Legal identifier", `${IDENTIFIER_LABELS[option?.type ?? identifierType]} ${form.identifierValue}`, 0],
                      ["Contact person", [form.contactName, form.contactPosition].filter(Boolean).join(", "), 1],
                      ["Email", form.contactEmail, 1],
                      ["Roles", ["Participant", ...roles.map(roleLabel)].join(", "), 2],
                    ] as [string, string, number][]
                  ).map(([label, value, index]) => (
                    <div key={label} className="ptf-kv-row">
                      <dt>{label}</dt>
                      <dd>{value || "—"}</dd>
                      <dd>{change(index)}</dd>
                    </div>
                  ))}
                </dl>
              </Card>
              <Card title="Admission checks">
                <p>
                  Your application requires the <Badge tone={level === "substantial" ? "warning" : "neutral"}>{level}</Badge> assurance level.{" "}
                  {ASSURANCE_EVIDENCE[level]}
                </p>
                <ul className="ptf-evidence">
                  {(["existence", "authorisation", "agreement", "didControl"] as const).map((c) => (
                    <li key={c}>
                      <span>{CHECK_LABELS[c].title}:</span> {CHECK_LABELS[c].evidence}
                    </li>
                  ))}
                </ul>
                <label className="ptf-check" style={{ marginTop: 14 }}>
                  <input type="checkbox" aria-required checked={declaration} onChange={(e) => setDeclaration(e.target.checked)} />
                  <span>
                    I declare that I am authorised to act for the applicant and to submit this application on its behalf.
                    <RequiredMark />
                  </span>
                </label>
              </Card>
            </>
          )}

          <ErrorText error={stepError || action.error} />
          <div className="ptf-step-actions">
            {step < STEPS.length - 1 ? (
              <button className="btn btn-primary" type="submit">
                Continue
              </button>
            ) : (
              <button className="btn btn-primary" type="submit" disabled={action.busy || !declaration}>
                {action.busy ? "Submitting…" : "Submit the application"}
              </button>
            )}
            {step > 0 && (
              <button type="button" className="btn-link" onClick={() => goTo(step - 1)}>
                Back
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
