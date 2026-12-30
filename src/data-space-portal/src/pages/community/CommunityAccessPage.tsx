import { useMock, useSession } from "../../auth/authContext";
import { ProviderAccess } from "../../components/access";
import { Notice, PageHeader } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function CommunityAccessPage() {
  const session = useSession();
  const mock = useMock();
  const profile = useProfile();
  const communityId = session?.communityId ?? "";

  if (!profile.accessAuthorization.enabled) {
    return (
      <div className="page">
        <PageHeader title="Access requests" />
        <Notice>The profile of this data space does not enable access authorization.</Notice>
      </div>
    );
  }

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Access requests to your members"
        subtitle="The hub forwards each request for an offering of a member to your platform, where the member decides. The platform returns the decision on the member's instruction and keeps a record of that instruction."
      />
      {mock && (
        <Notice tone="warning" title="Mock data">
          The actions below stand in for the decisions that your platform sends to the hub on the member's instruction.
        </Notice>
      )}
      <ProviderAccess filter={{ communityId }} decide={Boolean(mock)} showProvider />
    </div>
  );
}
