import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Appointment, Credential } from "../../api/types";
import { AppointmentBadge, CredentialStatusBadge, DeadlineBadge, MeasureBadge, ParticipantStatusBadge } from "../../components/badges";
import {
  ENTITY_LABELS,
  MEASURE_LABELS,
  countryName,
  credentialDisplayStatus,
  formatDate,
  formatDateTime,
  identifierText,
  roleLabel,
} from "../../components/format";
import { Card, Empty, KeyValues, Mono, Notice, PageHeader, QueryView, ReasonDialog } from "../../components/ui";
import { useOwnParticipant } from "./useOwnParticipant";

export function ParticipantOverviewPage() {
  const { id, participant } = useOwnParticipant();
  const measures = useQuery((hub) => hub.listMeasures({ participantId: id }), [id]);
  const credentials = useQuery((hub) => hub.listCredentials({ holderId: id }), [id]);
  const changes = useQuery((hub) => hub.listChangeRequests({ participantId: id, status: "pending" }), [id]);
  const hub = useHub();
  const action = useAction();
  const [relinquishing, setRelinquishing] = useState<Appointment | null>(null);

  const openMeasures = (measures.data ?? []).filter((m) => m.state === "open" || m.state === "hearing" || (m.appeal && !m.appeal.outcome));
  const current = (credentials.data?.items ?? []).filter((c) => !c.replacedBy && (c.status === "valid" || c.status === "suspended"));
  const expiring = current.filter((c) => credentialDisplayStatus(c) === "expiring");
  const membership: Credential | undefined = current.find((c) => c.type === "MembershipCredential");

  return (
    <div className="page ptf-wide">
      <QueryView query={participant}>
        {(p) => (
          <>
            <PageHeader title={p.legalName} status={<ParticipantStatusBadge status={p.status} />} section="3.5" />

            {openMeasures.map((m) => (
              <Notice key={m.id} tone={m.type === "warning" ? "warning" : "danger"} title={`${MEASURE_LABELS[m.type]}: ${m.breach}`}>
                {m.type === "warning" && m.remedyUntil && <>Remedy the breach by {formatDate(m.remedyUntil)}. </>}
                {m.type === "suspension" && <>Your credentials are suspended and you cannot conclude new agreements. </>}
                {m.type === "exclusion" && m.state === "hearing" && <>The steering function hears you before it decides on the exclusion. </>}
                {m.appeal && !m.appeal.outcome && <>Your appeal of {formatDate(m.appeal.filedAt)} is pending. </>}
                <Link to={`/participant/measures/${m.id}`}>Open</Link>
              </Notice>
            ))}
            {p.status === "withdrawing" && p.withdrawal && (
              <Notice tone="warning" title="Withdrawal pending">
                Your withdrawal takes effect on {formatDate(p.withdrawal.effectiveAt)}. <Link to="/participant/withdrawal">Manage</Link>
              </Notice>
            )}
            {expiring.map((c) => (
              <Notice key={c.id} tone="warning" title={`${c.type} expires on ${formatDate(c.validUntil)}`}>
                Renew it before it expires. <Link to="/participant/credentials">Credentials</Link>
              </Notice>
            ))}
            {(changes.data ?? []).length > 0 && <Notice>A change of your registered data is being verified by the issuer.</Notice>}

            <div className="ptf-grid-2">
              <Card title="Registered data" actions={<Link to="/participant/data">Change</Link>}>
                <KeyValues
                  rows={[
                    ["DID", p.did ? <Mono key="d">{p.did}</Mono> : "—"],
                    ["Type", ENTITY_LABELS[p.entityType] + (p.publicAdministration ? ", public administration" : "")],
                    ["Legal identifier", identifierText(p.legalIdentifier)],
                    ["Country", countryName(p.country)],
                    ["Assurance level", p.assuranceLevel],
                    ["Community", p.memberOf?.name ?? "—"],
                    ["Admitted", formatDate(p.admittedAt)],
                    ["Listed in the directory", p.listedSince ? `Since ${formatDate(p.listedSince)}` : "No"],
                  ]}
                />
              </Card>

              <div className="ptf-stack">
                <Card title="Membership" actions={<Link to="/participant/credentials">Credentials</Link>}>
                  {membership ? (
                    <KeyValues
                      rows={[
                        ["MembershipCredential", <CredentialStatusBadge key="s" credential={membership} />],
                        ["Issuer", membership.issuerName],
                        ["Valid until", formatDate(membership.validUntil)],
                      ]}
                    />
                  ) : (
                    <Empty>No valid MembershipCredential.</Empty>
                  )}
                </Card>
                <Card title="Connector" actions={<Link to="/participant/connector">Details</Link>}>
                  <KeyValues
                    rows={[
                      ["Operated by", p.hosting ? p.hosting.providerName : "The participant"],
                      ["DSP endpoint", p.connector ? <Mono key="e">{p.connector.dspEndpoint}</Mono> : "—"],
                      [
                        "Conformance test",
                        p.lastConformance ? `${p.lastConformance.passed ? "Passed" : "Failed"}, ${formatDateTime(p.lastConformance.ranAt)}` : "Not run",
                      ],
                    ]}
                  />
                </Card>
              </div>
            </div>

            <Card title="Appointed roles" className="ptf-spaced">
              {p.appointments.length === 0 ? (
                <Empty>The participant holds no appointed role.</Empty>
              ) : (
                <div className="ptf-stack">
                  {p.appointments.map((a) => (
                    <div key={a.id} className="ptf-check-item">
                      <div className="ptf-check-head">
                        <div>
                          <div className="ptf-check-title">{roleLabel(a.role)}</div>
                          <div className="ptf-check-required">
                            {a.scope.service ?? a.scope.population}
                            {a.scope.credentialTypes && ` · ${a.scope.credentialTypes.join(", ")}`} · until {formatDate(a.validUntil)}
                            {a.statusReason && ` · ${a.statusReason}`}
                          </div>
                        </div>
                        <div className="ptf-badges">
                          <AppointmentBadge status={a.status} />
                          {a.status !== "ended" && (
                            <button className="btn btn-secondary btn-sm" onClick={() => setRelinquishing(a)}>
                              Relinquish
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card title="Measures">
              <QueryView query={measures}>
                {(list) =>
                  list.length === 0 ? (
                    <Empty>No warning, suspension or exclusion has been applied.</Empty>
                  ) : (
                    <div className="ptf-stack">
                      {list.map((m) => (
                        <Link key={m.id} to={`/participant/measures/${m.id}`} className="ptf-check-item" style={{ display: "block", color: "inherit" }}>
                          <div className="ptf-check-head">
                            <div>
                              <div className="ptf-check-title">{m.breach}</div>
                              <div className="ptf-check-required">
                                {formatDate(m.createdAt)} · {m.createdBy}
                              </div>
                            </div>
                            <span className="ptf-badges">
                              {m.state === "open" && m.remedyUntil && <DeadlineBadge due={m.remedyUntil} label="Remedy" />}
                              <MeasureBadge measure={m} />
                            </span>
                          </div>
                        </Link>
                      ))}
                    </div>
                  )
                }
              </QueryView>
            </Card>

            {relinquishing && (
              <ReasonDialog
                title={`Relinquish the role ${roleLabel(relinquishing.role)}`}
                description="You remain a participant. The governing authority updates the trusted issuer list or the operator list, and any credential that depends on the role is revoked or reissued without it."
                confirmLabel="Relinquish the role"
                tone="danger"
                optional
                busy={action.busy}
                error={action.error}
                onClose={() => {
                  action.clearError();
                  setRelinquishing(null);
                }}
                onConfirm={async (reason) => {
                  if (await action.run(() => hub.relinquishAppointment(relinquishing.id, { reason }))) setRelinquishing(null);
                }}
              />
            )}
          </>
        )}
      </QueryView>
    </div>
  );
}
