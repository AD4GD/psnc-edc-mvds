import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { usePagedQuery, useQuery } from "../../api/apiContext";
import type { CommunityMember } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { ParticipantStatusBadge, StageBadge } from "../../components/badges";
import { ENTITY_LABELS, countryName, formatDate, identifierText } from "../../components/format";
import { PagedTable } from "../../components/Table";
import { useDebounced } from "../../components/useDebounced";
import { Badge, Card, Notice, PageHeader } from "../../components/ui";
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
  const [text, setText] = useState("");
  const q = useDebounced(text.trim());
  const communityId = session?.communityId ?? "";
  const members = usePagedQuery((hub, range) => hub.listCommunityMembers(communityId, { q: q || undefined, ...range }), [communityId, q]);
  const summary = useQuery((hub) => hub.getCommunitySummary(communityId), [communityId]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Members registered through your platform"
        subtitle="Members apply and sign the accession agreement in your platform, which submits them to the issuer through the hub interface. Each member makes offerings and agreements in its own name."
      />
      {!profile.communityRegistration.enabled && <Notice tone="warning">The profile no longer provides for community registration; no new members can be submitted.</Notice>}
      {summary.data && (
        <p>
          {summary.data.registered} registered: {summary.data.activeParticipants} active participants, of which {summary.data.naturalPersons} natural persons, and{" "}
          {summary.data.onboarding} still being onboarded.
        </p>
      )}
      <div className="ptf-filters">
        <input
          className="ptf-input"
          aria-label="Search the members"
          placeholder="Search by name, reference or legal identifier"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </div>
      <Card>
        <PagedTable<CommunityMember>
          query={members}
          rowKey={(m) => m.applicationId}
          onRowClick={(m) => navigate(`/community/members/${m.applicationId}`)}
          empty={q ? "No member matches the search." : "No member has been registered through your platform."}
          columns={[
            { header: "Member", cell: (m) => m.name },
            { header: "Legal identifier", cell: (m) => identifierText(m.legalIdentifier) },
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
    </div>
  );
}
