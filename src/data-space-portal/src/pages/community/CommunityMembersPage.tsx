import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { CommunityMember } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { ParticipantStatusBadge, StageBadge } from "../../components/badges";
import { ENTITY_LABELS, countryName, formatDate, identifierText } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, Notice, PageHeader, QueryView } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

function credentialBadge(m: CommunityMember) {
  if (!m.credentialStatus) return <Badge>Not issued</Badge>;
  const tone = m.credentialStatus === "valid" ? "success" : m.credentialStatus === "expired" ? "neutral" : "danger";
  return <Badge tone={tone}>{m.credentialStatus}</Badge>;
}

export function CommunityMembersPage() {
  const session = useSession();
  const profile = useProfile();
  const navigate = useNavigate();
  const communityId = session?.communityId ?? "";
  const members = useQuery((hub) => hub.listCommunityMembers(communityId), [communityId]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Members registered through your platform"
        subtitle="Members apply and sign the accession agreement in your platform, which submits them to the issuer through the hub interface. Each member makes offerings and agreements in its own name."
        section="3.4"
      />
      {!profile.communityRegistration.enabled && <Notice tone="warning">The profile no longer provides for community registration; no new members can be submitted.</Notice>}
      <QueryView query={members}>
        {(list) => {
          const active = list.filter((m) => m.participantStatus === "active");
          const pending = list.filter((m) => ["application", "verification", "decision", "setup", "issuance", "testing"].includes(m.stage));
          const persons = list.filter((m) => m.entityType === "naturalPerson" && m.participantStatus === "active");
          return (
            <>
              <p>
                {list.length} registered: {active.length} active participants, of which {persons.length} natural persons, and {pending.length} still being
                onboarded.
              </p>
              <Card>
                <Table<CommunityMember>
                  rows={list}
                  rowKey={(m) => m.applicationId}
                  onRowClick={(m) => navigate(`/community/members/${m.applicationId}`)}
                  empty="No member has been registered through your platform."
                  columns={[
                    {
                      header: "Member",
                      cell: (m) => (
                        <>
                          {m.name}
                          <span className="ptf-cell-sub">{identifierText(m.legalIdentifier)}</span>
                        </>
                      ),
                    },
                    { header: "Type", cell: (m) => ENTITY_LABELS[m.entityType] },
                    { header: "Country", cell: (m) => countryName(m.country) },
                    { header: "Onboarding", cell: (m) => <StageBadge stage={m.stage} /> },
                    { header: "Participant", cell: (m) => (m.participantStatus ? <ParticipantStatusBadge status={m.participantStatus} /> : "—") },
                    { header: "MembershipCredential", cell: credentialBadge },
                    { header: "Infrastructure", cell: (m) => (m.hosted ? "Hosted" : "Own") },
                    { header: "Registered", cell: (m) => formatDate(m.registeredAt) },
                  ]}
                />
              </Card>
            </>
          );
        }}
      </QueryView>
    </div>
  );
}
