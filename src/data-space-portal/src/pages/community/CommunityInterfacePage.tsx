import { useQuery } from "../../api/apiContext";
import type { CommunityRegistration } from "../../api/types";
import { useMock, useSession } from "../../auth/authContext";
import { useProfile } from "../../profile/profileContext";
import { CHECK_LABELS } from "../../components/format";
import { Card, KeyValues, Mono, Notice, PageHeader, QueryView } from "../../components/ui";

const EXAMPLE: CommunityRegistration = {
  applicant: {
    entityType: "naturalPerson",
    legalName: "Example holding (dairy)",
    legalIdentifier: { type: "nationalRegister", value: "BE-30000000", register: "National register of agricultural holdings" },
    country: "BE",
    contact: { name: "Example holding", email: "contact@holding.example" },
    publicAdministration: false,
  },
  agreement: { version: "0.2-draft", signedAt: "2027-01-15T09:00:00Z", signedBy: "Example holding", acceptanceRecord: "<id of the platform's record of the acceptance>" },
  confirmedChecks: [
    { id: "existence", evidence: "Identifier verified against the register when the member joined.", checkedAt: "2027-01-10T10:00:00Z" },
    { id: "authorisation", evidence: "The member confirmed its email address through a link sent to it.", checkedAt: "2027-01-15T09:00:00Z" },
    { id: "agreement", evidence: "The member accepted the accession agreement explicitly in the platform.", checkedAt: "2027-01-15T09:00:00Z" },
  ],
  setup: { mode: "hosted", hostingProviderId: "<participant id of the hosting provider>" },
};

export function CommunityInterfacePage() {
  const session = useSession();
  const mock = useMock();
  const profile = useProfile();
  const communityId = session?.communityId ?? "";
  const info = useQuery((hub) => hub.getCommunityInterface(communityId), [communityId]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Platform interface"
        subtitle="Your platform submits the applications of its members and the signed agreements to the issuer through this interface, and receives the result to show to the member."
      />
      <QueryView query={info}>
        {(i) => (
          <>
            <Card title="Appointment">
              <KeyValues
                rows={[
                  ["Population", i.population],
                  ["Checks the issuer repeats", i.repeatedChecks.map((c) => CHECK_LABELS[c].title).join("; ") || "None"],
                  ["Submission endpoint", <Mono key="e">POST {i.endpoint}</Mono>],
                  ["Result", <Mono key="r">GET {i.endpoint}/{"{registrationId}"}</Mono>],
                  ["Client ID", <Mono key="c">{i.clientId}</Mono>],
                ]}
              />
              <p className="ptf-muted" style={{ marginTop: 12 }}>
                The platform authenticates with the client credentials issued for this appointment. Where the platform manages a member's offerings and
                agreements, it acts only on that member's instructions given in the platform.
              </p>
            </Card>
            <Card title="Submission">
              <p>
                The member's acceptance of the accession agreement must be explicit, and the platform records it. Acceptance of the platform's own terms of
                use does not count.
              </p>
              <pre className="ptf-code">{JSON.stringify(EXAMPLE, null, 2)}</pre>
            </Card>
            {profile.accessAuthorization.enabled && (
              <Card title="Access requests">
                <p>
                  Requests for the offerings of your members that are available on request reach your platform, where the member decides. The platform sends
                  the decision on the member's instruction and keeps a record of that instruction. Under the policy and registry mechanisms, it also reports when
                  an approval has taken effect.
                </p>
                <KeyValues
                  rows={[
                    ["Requests", <Mono key="l">GET /access-requests?communityId={i.communityId}&amp;status=pending</Mono>],
                    ["Mechanism of a member", <Mono key="m">PUT /participants/{"{id}"}/access-mechanism</Mono>],
                    ["Decision", <Mono key="d">POST /access-requests/{"{id}"}/decision</Mono>],
                    ["Approval in effect", <Mono key="e">POST /access-authorizations/{"{id}"}/effect</Mono>],
                    ["Withdrawal", <Mono key="w">POST /access-authorizations/{"{id}"}/withdrawal</Mono>],
                  ]}
                />
              </Card>
            )}
            {mock && (
              <Notice tone="warning" title="Mock data">
                Use <strong>Simulate a community registration</strong> in the bar at the top to send a submission like this one.
              </Notice>
            )}
          </>
        )}
      </QueryView>
    </div>
  );
}
