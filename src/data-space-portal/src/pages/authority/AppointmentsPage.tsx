import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub, usePagedQuery } from "../../api/apiContext";
import type { AdmissionCheckId, AppointedRole, Appointment } from "../../api/types";
import { hasFunction, useSession } from "../../auth/authContext";
import { AppointmentBadge } from "../../components/badges";
import { CHECK_LABELS, dateInputToIso, daysUntil, formatDate, roleLabel, todayPlusDays } from "../../components/format";
import { ParticipantPicker, type PickerOption } from "../../components/ParticipantPicker";
import { PagedTable } from "../../components/Table";
import { Badge, Card, ErrorText, Field, Modal, Notice, PageHeader, ReasonDialog, RequiredMark, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

const ROLES: AppointedRole[] = ["issuer", "sharedServiceOperator", "hostingProvider", "communityRegistration"];
const SERVICES = ["Issuer service", "Trusted issuer list", "Participant directory", "Onboarding portal", "Catalogue", "Access requests", "Hosting"];

const REQUIREMENTS: Record<AppointedRole, string> = {
  issuer: "issuer requirements and that it will not issue its own MembershipCredential",
  sharedServiceOperator: "service levels and continuity of the service",
  hostingProvider: "separate key and credential stores per hosted participant and the hosting agreement",
  communityRegistration: "the community's ability to perform the admission checks it will confirm",
};

function AppointDialog({ onClose }: { onClose: () => void }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const [participant, setParticipant] = useState<PickerOption | null>(null);
  const [role, setRole] = useState<AppointedRole>("issuer");
  const [types, setTypes] = useState<string[]>(["MembershipCredential"]);
  const [population, setPopulation] = useState("");
  const [membersOnly, setMembersOnly] = useState(false);
  const [service, setService] = useState(SERVICES[0]);
  const [repeated, setRepeated] = useState<AdmissionCheckId[]>(profile.communityRegistration.repeatedChecks);
  const [defaultUntil] = useState(() => todayPlusDays(3 * 365));
  const [until, setUntil] = useState(defaultUntil);
  const [baseline, setBaseline] = useState(false);
  const [requirements, setRequirements] = useState(false);
  const credentialTypes = ["MembershipCredential", "FederatedCatalogCredential", ...profile.acceptedCredentials.map((c) => c.type), ...(profile.delegation.enabled ? ["DelegationCredential"] : []), ...(profile.accessAuthorization.mechanisms.includes("credential") ? ["AccessAuthorizationCredential"] : [])];
  const level = profile.assuranceLevels.find((r) => r.appliesTo === role)?.level ?? "basic";
  const services = SERVICES.filter((s) => s !== "Access requests" || profile.accessAuthorization.enabled);
  const roles = ROLES.filter((r) => r !== "communityRegistration" || profile.communityRegistration.enabled);

  const submit = async () => {
    if (!participant) return;
    const participantId = participant.value;
    const scope =
      role === "issuer"
        ? { credentialTypes: types, population, membersOnly: membersOnly || undefined }
        : role === "sharedServiceOperator"
          ? { service }
          : role === "communityRegistration"
            ? { population, repeatedChecks: repeated }
            : { population };
    if (await action.run(() => hub.createAppointment({ participantId, role, scope, validUntil: dateInputToIso(until), baselineVerified: baseline, roleRequirementsVerified: requirements }))) onClose();
  };

  return (
    <Modal
      title="Appoint"
      wide
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={action.busy || !participant || !baseline || !requirements} onClick={submit}>
            Record the written appointment
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">
        Issuers, shared-service operators, hosting providers and communities that register their members hold positions of trust and need a written appointment
       . The profile requires the <strong>{level}</strong> assurance level for this role.
      </p>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Participant" required>
          <ParticipantPicker
            value={participant}
            onChange={setParticipant}
            search={(h, q, limit) =>
              h.listParticipants({ q: q || undefined, status: ["active"], limit }).then((page) => ({
                total: page.total,
                items: page.items.map((p) => ({ value: p.id, label: p.legalName, detail: p.assuranceLevel })),
              }))
            }
          />
        </Field>
        <Field label="Role" required>
          <select value={role} onChange={(e) => setRole(e.target.value as AppointedRole)}>
            {roles.map((r) => (
              <option key={r} value={r}>
                {roleLabel(r)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Valid until" required>
          <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        {role === "sharedServiceOperator" && (
          <Field label="Shared service" required>
            <select value={service} onChange={(e) => setService(e.target.value)}>
              {services.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </Field>
        )}
        {role === "issuer" && (
          <Field label="Population" required hint='For example "membership credentials for the members of community X".'>
            <input value={population} onChange={(e) => setPopulation(e.target.value)} />
          </Field>
        )}
      </div>
      {(role === "hostingProvider" || role === "communityRegistration") && (
        <div className="ptf-form-grid ptf-form-grid-2">
          <Field label="Population" info={'The organisations the appointment covers, for example "the members of community X".'}>
            <input value={population} onChange={(e) => setPopulation(e.target.value)} />
          </Field>
        </div>
      )}
      {role === "issuer" && (
        <Field label="Credential types the issuer may issue" required>
          <div className="ptf-stack" style={{ gap: 6 }}>
            {credentialTypes.map((t) => (
              <label key={t} className="ptf-check">
                <input type="checkbox" checked={types.includes(t)} onChange={(e) => setTypes((ts) => (e.target.checked ? [...ts, t] : ts.filter((x) => x !== t)))} />
                <span>{t}</span>
              </label>
            ))}
          </div>
        </Field>
      )}
      {role === "issuer" && (
        <label className="ptf-check">
          <input type="checkbox" checked={membersOnly} onChange={(e) => setMembersOnly(e.target.checked)} />
          <span>The appointment covers only the members of the issuer's own organisation.</span>
        </label>
      )}
      {role === "communityRegistration" && (
        <Field label="Checks the issuer repeats" hint="The checks that the profile requires the issuer to repeat cannot be removed.">
          <div className="ptf-stack" style={{ gap: 6 }}>
            {(["existence", "authorisation", "agreement"] as const).map((c) => (
              <label key={c} className="ptf-check">
                <input type="checkbox" checked={repeated.includes(c)} disabled={profile.communityRegistration.repeatedChecks.includes(c)} onChange={(e) => setRepeated((rs) => (e.target.checked ? [...rs, c] : rs.filter((x) => x !== c)))} />
                <span>{CHECK_LABELS[c].title}</span>
              </label>
            ))}
          </div>
        </Field>
      )}
      <label className="ptf-check">
        <input type="checkbox" aria-required checked={baseline} onChange={(e) => setBaseline(e.target.checked)} />
        <span>
          The organisation meets the security baseline.
          <RequiredMark />
        </span>
      </label>
      <label className="ptf-check">
        <input type="checkbox" aria-required checked={requirements} onChange={(e) => setRequirements(e.target.checked)} />
        <span>
          The organisation meets the requirements of the role: {REQUIREMENTS[role]}.
          <RequiredMark />
        </span>
      </label>
      <ErrorText error={action.error} />
    </Modal>
  );
}

export function AppointmentsPage() {
  const session = useSession();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const steering = hasFunction(session, "steering");
  const appointments = usePagedQuery((h, range) => h.listAppointments(range), []);
  const [appointing, setAppointing] = useState(false);
  const [ending, setEnding] = useState<{ appointment: Appointment; status: "suspended" | "ended" } | null>(null);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Appointments"
        subtitle="Holders of appointed roles and the scope of each appointment. Appointed roles are reviewed at regular intervals."
        actions={
          <button className="btn btn-primary" disabled={!steering} onClick={() => setAppointing(true)}>
            Appoint
          </button>
        }
      />
      {!steering && <Notice>Appointments are decided by the steering function.</Notice>}
      <p className="ptf-muted">
        Review interval: <Timing value={profile.timing.appointedRoleReview} />. An issuer appointment also changes the trusted issuer list, which takes effect once a
        new version is <Link to="/authority/trusted-issuers">published</Link>.
      </p>
      <ErrorText error={ending ? null : action.error} />
      <Card>
        <PagedTable<Appointment>
          query={appointments}
          rowKey={(a) => a.id}
          empty="No role has been appointed."
          columns={[
            { header: "Role", cell: (a) => <Badge tone="info">{roleLabel(a.role)}</Badge> },
            { header: "Holder", cell: (a) => <Link to={`/authority/participants/${a.participantId}`}>{a.organisationName}</Link> },
            { header: "Scope", cell: (a) => a.scope.service ?? a.scope.population ?? "—" },
            { header: "Members only", cell: (a) => (a.role === "issuer" ? (a.scope.membersOnly ? "Yes" : "No") : "—") },
            { header: "Credential types", cell: (a) => a.scope.credentialTypes?.join(", ") ?? "—" },
            { header: "Checks the issuer repeats", cell: (a) => a.scope.repeatedChecks?.map((c) => CHECK_LABELS[c].title).join(", ") ?? "—" },
            { header: "Appointed", cell: (a) => formatDate(a.appointedAt) },
            { header: "Valid until", cell: (a) => formatDate(a.validUntil) },
            {
              header: "Next review",
              cell: (a) =>
                a.status === "active" && daysUntil(a.nextReviewAt) <= 60 ? <Badge tone="warning">{formatDate(a.nextReviewAt)}</Badge> : formatDate(a.nextReviewAt),
            },
            { header: "Status", cell: (a) => <AppointmentBadge status={a.status} /> },
            { header: "Reason", cell: (a) => a.statusReason ?? "—" },
            {
              header: "Actions",
              cell: (a) =>
                a.status !== "ended" && steering ? (
                  <span className="ptf-actions">
                    <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.reviewAppointment(a.id, {}))}>
                      Record review
                    </button>
                    {a.status === "active" && (
                      <button className="btn btn-secondary btn-sm" onClick={() => setEnding({ appointment: a, status: "suspended" })}>
                        Suspend
                      </button>
                    )}
                    <button className="btn btn-danger btn-sm" onClick={() => setEnding({ appointment: a, status: "ended" })}>
                      End
                    </button>
                  </span>
                ) : null,
            },
          ]}
        />
      </Card>
      {appointing && <AppointDialog onClose={() => setAppointing(false)} />}
      {ending && (
        <ReasonDialog
          title={`${ending.status === "ended" ? "End" : "Suspend"} the appointment of ${ending.appointment.organisationName}`}
          description={
            ending.appointment.role === "communityRegistration"
              ? "A community that registered a member not meeting the admission criteria may lose its appointment."
              : ending.appointment.role === "issuer"
                ? "The issuer is removed from the trusted issuer list once its participants have received credentials from another issuer."
                : undefined
          }
          confirmLabel={ending.status === "ended" ? "End" : "Suspend"}
          tone="danger"
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setEnding(null);
          }}
          onConfirm={async (reason) => {
            if (await action.run(() => hub.endAppointment(ending.appointment.id, { status: ending.status, reason }))) setEnding(null);
          }}
        />
      )}
    </div>
  );
}
