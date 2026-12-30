import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAction, useHub, usePagedQuery, useQuery } from "../../api/apiContext";
import type { Appointment, Credential, Measure } from "../../api/types";
import { AppointmentBadge, CredentialStatusBadge, DeadlineBadge, MeasureBadge, ParticipantStatusBadge } from "../../components/badges";
import {
  ENTITY_LABELS,
  MEASURE_LABELS,
  countryName,
  credentialDisplayStatus,
  formatDate,
  identifierText,
  roleLabel,
} from "../../components/format";
import { ConformanceStatus } from "../../components/Conformance";
import { PagedTable, Table } from "../../components/Table";
import { Card, Empty, KeyValues, Mono, Notice, PageHeader, QueryView, ReasonDialog } from "../../components/ui";
import { useOwnParticipant } from "./useOwnParticipant";

/** Each measure of the lists once, the newest first. */
function mergeMeasures(...lists: (Measure[] | undefined)[]): Measure[] {
  const byId = new Map(lists.flatMap((list) => list ?? []).map((m) => [m.id, m]));
  return [...byId.values()].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export function ParticipantOverviewPage() {
  const { id, participant } = useOwnParticipant();
  const navigate = useNavigate();
  const measures = usePagedQuery((hub, range) => hub.listMeasures({ participantId: id, ...range }), [id]);
  const openMeasures = useQuery((hub) => hub.listMeasures({ participantId: id, open: true, limit: 100 }), [id]);
  const appealedMeasures = useQuery((hub) => hub.listMeasures({ participantId: id, appealPending: true, limit: 100 }), [id]);
  const credentials = useQuery((hub) => hub.listCredentials({ holderId: id, status: ["valid", "suspended"], limit: 100 }), [id]);
  const changes = useQuery((hub) => hub.listChangeRequests({ participantId: id, status: "pending", limit: 1 }), [id]);
  const hub = useHub();
  const action = useAction();
  const [relinquishing, setRelinquishing] = useState<Appointment | null>(null);

  const attention = mergeMeasures(openMeasures.data?.items, appealedMeasures.data?.items);
  const current = (credentials.data?.items ?? []).filter((c) => !c.replacedBy);
  const expiring = current.filter((c) => credentialDisplayStatus(c) === "expiring");
  const membership: Credential | undefined = current.find((c) => c.type === "MembershipCredential");

  return (
    <div className="page ptf-wide">
      <QueryView query={participant}>
        {(p) => (
          <>
            <PageHeader
              title={p.legalName}
              status={<ParticipantStatusBadge status={p.status} />}
              actions={
                (p.status === "active" || p.status === "suspended") && (
                  <Link to="/participant/withdrawal" className="btn btn-secondary">
                    Withdraw from the data space
                  </Link>
                )
              }
            />

            {attention.map((m) => (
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
                The issuer renews it before it expires, after verifying your registered data and testing your connector again.{" "}
                <Link to="/participant/credentials">Credentials</Link>
              </Notice>
            ))}
            {(changes.data?.total ?? 0) > 0 && <Notice>A change of your registered data is being verified by the issuer.</Notice>}

            <div className="ptf-stack">
              <Card title="Registered data" actions={<Link to="/participant/data">Change</Link>}>
                <KeyValues
                  rows={[
                    ["DID", p.did ? <Mono key="d">{p.did}</Mono> : "—"],
                    ["Type", ENTITY_LABELS[p.entityType]],
                    ["Public administration", p.publicAdministration ? "Yes" : "No"],
                    ["Legal identifier", identifierText(p.legalIdentifier)],
                    ["Country", countryName(p.country)],
                    ["Assurance level", p.assuranceLevel],
                    ["Community", p.memberOf?.name ?? "—"],
                    ["Admitted", formatDate(p.admittedAt)],
                    ["Listed in the directory since", p.listedSince ? formatDate(p.listedSince) : "Not listed"],
                  ]}
                />
              </Card>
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
                    ["Conformance test", <ConformanceStatus key="c" result={p.lastConformance} />],
                  ]}
                />
              </Card>
            </div>

            <Card title="Appointed roles" className="ptf-spaced">
              {p.appointments.length === 0 ? (
                <Empty>The participant holds no appointed role.</Empty>
              ) : (
                <Table
                  rows={p.appointments}
                  rowKey={(a) => a.id}
                  columns={[
                    { header: "Role", cell: (a) => roleLabel(a.role) },
                    { header: "Scope", cell: (a) => a.scope.service ?? a.scope.population ?? "—" },
                    { header: "Credential types", cell: (a) => a.scope.credentialTypes?.join(", ") ?? "—" },
                    { header: "Valid until", cell: (a) => formatDate(a.validUntil) },
                    { header: "Status", cell: (a) => <AppointmentBadge status={a.status} /> },
                    { header: "Reason", cell: (a) => a.statusReason ?? "—" },
                    {
                      header: "Actions",
                      cell: (a) =>
                        a.status !== "ended" && (
                          <button className="btn btn-secondary btn-sm" onClick={() => setRelinquishing(a)}>
                            Relinquish
                          </button>
                        ),
                    },
                  ]}
                />
              )}
            </Card>

            <Card title="Measures">
              <PagedTable
                query={measures}
                rowKey={(m) => m.id}
                onRowClick={(m) => navigate(`/participant/measures/${m.id}`)}
                empty="No warning, suspension or exclusion has been applied."
                columns={[
                  { header: "Measure", cell: (m) => MEASURE_LABELS[m.type] },
                  { header: "State", cell: (m) => <MeasureBadge measure={m} /> },
                  { header: "Breach", cell: (m) => m.breach },
                  { header: "Created", cell: (m) => formatDate(m.createdAt) },
                  { header: "Created by", cell: (m) => m.createdBy },
                  { header: "Remedy by", cell: (m) => formatDate(m.remedyUntil) },
                  { header: "Time left", cell: (m) => (m.state === "open" && m.remedyUntil ? <DeadlineBadge due={m.remedyUntil} label="Remedy" /> : "—") },
                ]}
              />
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
