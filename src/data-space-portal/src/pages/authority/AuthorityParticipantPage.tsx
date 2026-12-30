import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useAction, useHub, usePagedQuery, useQuery } from "../../api/apiContext";
import type { MeasureType, Participant } from "../../api/types";
import { hasFunction, useSession } from "../../auth/authContext";
import { AppointmentBadge, CredentialStatusBadge, MeasureBadge, ParticipantStatusBadge } from "../../components/badges";
import {
  ENTITY_LABELS,
  MEASURE_LABELS,
  countryName,
  dateInputToIso,
  formatDate,
  identifierText,
  roleLabel,
  todayPlusDays,
} from "../../components/format";
import { ConformanceStatus } from "../../components/Conformance";
import { CredentialActions } from "../../components/CredentialActions";
import { MeasureDetail } from "../../components/MeasureDetail";
import { PagedTable, Table } from "../../components/Table";
import { Card, Empty, ErrorText, Field, KeyValues, Modal, Mono, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

/** The `issuerId` of the credentials that the governing authority issued itself. */
const GOVERNING_AUTHORITY = "governing-authority";

function NewMeasureDialog({ participant, type, onClose }: { participant: Participant; type: MeasureType; onClose: () => void }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const [earliest] = useState(() => todayPlusDays(profile.timing.remedyPeriod.value));
  const [breach, setBreach] = useState("");
  const [remedyUntil, setRemedyUntil] = useState(earliest);
  const [emergency, setEmergency] = useState(false);

  const submit = async () => {
    const body =
      type === "warning"
        ? { type, breach: breach.trim(), remedyUntil: dateInputToIso(remedyUntil) }
        : type === "suspension"
          ? { type, breach: breach.trim(), emergency }
          : { type, breach: breach.trim() };
    if (await action.run(() => hub.createMeasure(participant.id, body))) onClose();
  };

  return (
    <Modal
      title={`${MEASURE_LABELS[type]}: ${participant.legalName}`}
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className={`btn ${type === "warning" ? "btn-primary" : "btn-danger"}`} disabled={action.busy || !breach.trim()} onClick={submit}>
            {type === "exclusion" ? "Open the hearing" : `Apply the ${type}`}
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">
        {type === "warning" && "For a breach that can be remedied. The participant gets a period to remedy it."}
        {type === "suspension" && "For an unremedied breach, or an incident that endangers other participants. All credentials of the participant are suspended and it cannot conclude new agreements."}
        {type === "exclusion" &&
          "For a serious or repeated breach. The participant is heard first; the steering function then decides. An exclusion revokes all credentials and removes the participant from the directory."}
      </p>
      <Field label="Breach" required>
        <textarea rows={4} value={breach} onChange={(e) => setBreach(e.target.value)} />
      </Field>
      {type === "warning" && (
        <Field label="Remedy by" required hint={<>At least <Timing value={profile.timing.remedyPeriod} />.</>}>
          <input type="date" min={earliest} value={remedyUntil} onChange={(e) => setRemedyUntil(e.target.value)} />
        </Field>
      )}
      {type === "suspension" && (
        <label className="ptf-check">
          <input type="checkbox" checked={emergency} onChange={(e) => setEmergency(e.target.checked)} />
          <span>
            Emergency suspension with immediate effect; status lists are updated within <Timing value={profile.timing.emergencySuspension} />.
          </span>
        </label>
      )}
      <ErrorText error={action.error} />
    </Modal>
  );
}

export function AuthorityParticipantPage() {
  const { participantId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const session = useSession();
  const participant = useQuery((hub) => hub.getParticipant(participantId), [participantId]);
  const credentials = usePagedQuery((hub, range) => hub.listCredentials({ holderId: participantId, ...range }), [participantId]);
  const measures = usePagedQuery((hub, range) => hub.listMeasures({ participantId, ...range }), [participantId]);
  const [newMeasure, setNewMeasure] = useState<MeasureType | null>(null);
  const selected = params.get("measure");
  const admission = hasFunction(session, "admission");
  const steering = hasFunction(session, "steering");

  return (
    <div className="page ptf-wide">
      <QueryView query={participant}>
        {(p) => {
          const canMeasure = ["active", "suspended", "withdrawing"].includes(p.status);
          return (
            <>
              <PageHeader
                title={p.legalName}
                back={{ to: "/authority/participants", label: "Participants" }}
                status={<ParticipantStatusBadge status={p.status} />}
                actions={
                  <>
                    {canMeasure && (
                      <>
                        <button className="btn btn-secondary btn-sm" disabled={!admission} title={admission ? undefined : "Admission function"} onClick={() => setNewMeasure("warning")}>
                          Warn
                        </button>
                        <button className="btn btn-danger btn-sm" disabled={!admission || p.status === "suspended"} title={admission ? undefined : "Admission function"} onClick={() => setNewMeasure("suspension")}>
                          Suspend
                        </button>
                        <button className="btn btn-danger btn-sm" disabled={!steering} title={steering ? undefined : "Steering function"} onClick={() => setNewMeasure("exclusion")}>
                          Propose exclusion
                        </button>
                      </>
                    )}
                  </>
                }
              />

              {selected && (
                <div className="ptf-stack" style={{ marginBottom: 16 }}>
                  <MeasureView id={selected} />
                  <div>
                    <button className="btn btn-secondary btn-sm" onClick={() => setParams({})}>
                      Close the measure
                    </button>
                  </div>
                </div>
              )}

              <div className="ptf-stack">
                <Card title="Registered data">
                  <KeyValues
                    rows={[
                      ["DID", p.did ? <Mono key="d">{p.did}</Mono> : "—"],
                      ["Type", ENTITY_LABELS[p.entityType]],
                      ["Public administration", p.publicAdministration ? "Yes" : "No"],
                      ["Legal identifier", identifierText(p.legalIdentifier)],
                      ["Country", countryName(p.country)],
                      ["Assurance level", p.assuranceLevel],
                      ["Contact person", p.contact.name],
                      ["Contact email", p.contact.email],
                      ["Community", p.memberOf?.name ?? "—"],
                      ["Admitted", formatDate(p.admittedAt)],
                      ["Application", p.applicationId ? <Link key="a" to={`/authority/applications/${p.applicationId}`}>Open</Link> : "—"],
                      ...(p.withdrawal ? [["Withdrawal takes effect", formatDate(p.withdrawal.effectiveAt)] as [string, string]] : []),
                    ]}
                  />
                </Card>
                <Card title="Connector">
                  <KeyValues
                    rows={[
                      ["Operated by", p.hosting ? p.hosting.providerName : "The participant"],
                      ["DSP endpoint", p.connector ? <Mono key="e">{p.connector.dspEndpoint}</Mono> : "—"],
                      ["Credential service", p.connector ? <Mono key="c">{p.connector.credentialService}</Mono> : "—"],
                      ["Listed in directory since", p.listedSince ? formatDate(p.listedSince) : "Not listed"],
                      ["Conformance test", <ConformanceStatus key="c" result={p.lastConformance} />],
                    ]}
                  />
                </Card>
              </div>

              <Card title="Measures" className="ptf-spaced">
                <PagedTable
                  query={measures}
                  rowKey={(m) => m.id}
                  onRowClick={(m) => setParams({ measure: m.id })}
                  empty="No measure has been applied."
                  columns={[
                    { header: "Measure", cell: (m) => MEASURE_LABELS[m.type] },
                    { header: "State", cell: (m) => <MeasureBadge measure={m} /> },
                    { header: "Breach", cell: (m) => m.breach },
                    { header: "Created", cell: (m) => formatDate(m.createdAt) },
                    { header: "Created by", cell: (m) => m.createdBy },
                    { header: "Appeal", cell: (m) => (m.appeal ? (m.appeal.outcome ?? "pending") : "—") },
                  ]}
                />
              </Card>

              <Card title="Credentials">
                <PagedTable
                  query={credentials}
                  rowKey={(c) => c.id}
                  empty="No credential has been issued."
                  columns={[
                    { header: "Type", cell: (c) => c.type },
                    { header: "Issuer", cell: (c) => c.issuerName },
                    { header: "Valid from", cell: (c) => formatDate(c.validFrom) },
                    { header: "Valid until", cell: (c) => formatDate(c.validUntil) },
                    { header: "Status", cell: (c) => <CredentialStatusBadge credential={c} /> },
                    { header: "Reason", cell: (c) => c.statusReason ?? "—" },
                    { header: "Actions", cell: (c) => (admission && c.issuerId === GOVERNING_AUTHORITY ? <CredentialActions credential={c} /> : null) },
                  ]}
                />
              </Card>

              <Card title="Appointed roles">
                {p.appointments.length === 0 ? (
                  <Empty>None.</Empty>
                ) : (
                  <Table
                    rows={p.appointments}
                    rowKey={(a) => a.id}
                    columns={[
                      { header: "Role", cell: (a) => roleLabel(a.role) },
                      { header: "Scope", cell: (a) => a.scope.service ?? a.scope.population ?? "—" },
                      { header: "Until", cell: (a) => formatDate(a.validUntil) },
                      { header: "Status", cell: (a) => <AppointmentBadge status={a.status} /> },
                    ]}
                  />
                )}
              </Card>

              {newMeasure && <NewMeasureDialog participant={p} type={newMeasure} onClose={() => setNewMeasure(null)} />}
            </>
          );
        }}
      </QueryView>
    </div>
  );
}

function MeasureView({ id }: { id: string }) {
  const measure = useQuery((hub) => hub.getMeasure(id), [id]);
  return <QueryView query={measure}>{(m) => <MeasureDetail measure={m} viewer="authority" />}</QueryView>;
}
