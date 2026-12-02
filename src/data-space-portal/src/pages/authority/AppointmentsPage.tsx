import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { AdmissionCheckId, AppointedRole, Appointment } from "../../api/types";
import { hasFunction, useSession } from "../../auth/authContext";
import { AppointmentBadge } from "../../components/badges";
import { CHECK_LABELS, dateInputToIso, daysUntil, formatDate, roleLabel, todayPlusDays } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, ErrorText, Field, Modal, Notice, PageHeader, QueryView, ReasonDialog, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

const ROLES: AppointedRole[] = ["issuer", "sharedServiceOperator", "hostingProvider", "communityRegistration"];
const SERVICES = ["Issuer service", "Trusted issuer list", "Participant directory", "Onboarding portal", "Catalogue", "Hosting"];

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
  const participants = useQuery((h) => h.listParticipants({ status: ["active"] }), []);
  const [participantId, setParticipantId] = useState("");
  const [role, setRole] = useState<AppointedRole>("issuer");
  const [types, setTypes] = useState<string[]>(["MembershipCredential"]);
  const [population, setPopulation] = useState("");
  const [service, setService] = useState(SERVICES[0]);
  const [repeated, setRepeated] = useState<AdmissionCheckId[]>(profile.communityRegistration.repeatedChecks);
  const [defaultUntil] = useState(() => todayPlusDays(3 * 365));
  const [until, setUntil] = useState(defaultUntil);
  const [baseline, setBaseline] = useState(false);
  const [requirements, setRequirements] = useState(false);
  const credentialTypes = ["MembershipCredential", "FederatedCatalogCredential", ...profile.acceptedCredentials.map((c) => c.type), ...(profile.delegation.enabled ? ["DelegationCredential"] : [])];
  const level = profile.assuranceLevels.find((r) => r.appliesTo === role)?.level ?? "basic";
  const roles = ROLES.filter((r) => r !== "communityRegistration" || profile.communityRegistration.enabled);

  const submit = async () => {
    const scope =
      role === "issuer"
        ? { credentialTypes: types, population }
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
          <button className="btn btn-primary" disabled={action.busy || !participantId || !baseline || !requirements} onClick={submit}>
            Record the written appointment
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">
        Issuers, shared-service operators, hosting providers and communities that register their members hold positions of trust and need a written appointment
       . The profile requires the <strong>{level}</strong> assurance level for this role.
      </p>
      <div className="ptf-form-grid">
        <Field label="Participant">
          <select value={participantId} onChange={(e) => setParticipantId(e.target.value)}>
            <option value="">Select…</option>
            {(participants.data?.items ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.legalName} ({p.assuranceLevel})
              </option>
            ))}
          </select>
        </Field>
        <Field label="Role">
          <select value={role} onChange={(e) => setRole(e.target.value as AppointedRole)}>
            {roles.map((r) => (
              <option key={r} value={r}>
                {roleLabel(r)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Valid until">
          <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        {role === "sharedServiceOperator" ? (
          <Field label="Shared service">
            <select value={service} onChange={(e) => setService(e.target.value)}>
              {SERVICES.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </Field>
        ) : (
          <Field label="Population" hint={role === "issuer" ? 'For example "membership credentials for the members of community X".' : undefined}>
            <input value={population} onChange={(e) => setPopulation(e.target.value)} />
          </Field>
        )}
      </div>
      {role === "issuer" && (
        <Field label="Credential types the issuer may issue">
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
      {role === "communityRegistration" && (
        <Field label="Checks the issuer repeats">
          <div className="ptf-stack" style={{ gap: 6 }}>
            {(["existence", "authorisation", "agreement"] as const).map((c) => (
              <label key={c} className="ptf-check">
                <input type="checkbox" checked={repeated.includes(c)} onChange={(e) => setRepeated((rs) => (e.target.checked ? [...rs, c] : rs.filter((x) => x !== c)))} />
                <span>{CHECK_LABELS[c].title}</span>
              </label>
            ))}
          </div>
        </Field>
      )}
      <label className="ptf-check">
        <input type="checkbox" checked={baseline} onChange={(e) => setBaseline(e.target.checked)} />
        <span>The organisation meets the security baseline.</span>
      </label>
      <label className="ptf-check">
        <input type="checkbox" checked={requirements} onChange={(e) => setRequirements(e.target.checked)} />
        <span>The organisation meets the requirements of the role: {REQUIREMENTS[role]}.</span>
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
  const appointments = useQuery((h) => h.listAppointments(), []);
  const [appointing, setAppointing] = useState(false);
  const [ending, setEnding] = useState<{ appointment: Appointment; status: "suspended" | "ended" } | null>(null);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Appointments"
        subtitle="Holders of appointed roles and the scope of each appointment. Appointed roles are reviewed at regular intervals."
        section="1.3, 4.2, 9.2, 11.2"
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
        <QueryView query={appointments}>
          {(list) => (
            <Table<Appointment>
              rows={[...list].sort((a, b) => ROLES.indexOf(a.role) - ROLES.indexOf(b.role))}
              rowKey={(a) => a.id}
              empty="No role has been appointed."
              columns={[
                { header: "Role", cell: (a) => <Badge tone="info">{roleLabel(a.role)}</Badge> },
                { header: "Holder", cell: (a) => <Link to={`/authority/participants/${a.participantId}`}>{a.organisationName}</Link> },
                {
                  header: "Scope",
                  cell: (a) => (
                    <>
                      {a.scope.service ?? a.scope.population}
                      {a.scope.credentialTypes && <span className="ptf-cell-sub">{a.scope.credentialTypes.join(", ")}</span>}
                      {a.scope.repeatedChecks && <span className="ptf-cell-sub">Issuer repeats: {a.scope.repeatedChecks.map((c) => CHECK_LABELS[c].title.toLowerCase()).join(", ")}</span>}
                    </>
                  ),
                },
                { header: "Appointed", cell: (a) => `${formatDate(a.appointedAt)} – ${formatDate(a.validUntil)}` },
                {
                  header: "Next review",
                  cell: (a) => (
                    <>
                      {formatDate(a.nextReviewAt)}
                      {a.status === "active" && daysUntil(a.nextReviewAt) <= 60 && <span className="ptf-cell-sub"><Badge tone="warning">Due soon</Badge></span>}
                    </>
                  ),
                },
                { header: "Status", cell: (a) => <><AppointmentBadge status={a.status} />{a.statusReason && <span className="ptf-cell-sub">{a.statusReason}</span>}</> },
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
          )}
        </QueryView>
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
