import { useQuery } from "../../api/apiContext";
import type { CommunityRegistration } from "../../api/types";
import { useMock, useSession } from "../../auth/authContext";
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
  agreement: { version: "0.1-draft", signedAt: "2027-01-15T09:00:00Z", signedBy: "Example holding" },
  confirmedChecks: [
    { id: "existence", evidence: "Identifier verified against the register when the member joined.", checkedAt: "2027-01-10T10:00:00Z" },
    { id: "authorisation", evidence: "The member signed in with its platform account.", checkedAt: "2027-01-15T09:00:00Z" },
    { id: "agreement", evidence: "Accession agreement signed in the platform.", checkedAt: "2027-01-15T09:00:00Z" },
  ],
  setup: { mode: "hosted", hostingProviderId: "<participant id of the hosting provider>" },
};

export function CommunityInterfacePage() {
  const session = useSession();
  const mock = useMock();
  const communityId = session?.communityId ?? "";
  const info = useQuery((hub) => hub.getCommunityInterface(communityId), [communityId]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Platform interface"
        subtitle="Your platform submits the applications of its members and the signed agreements to the issuer through this interface, and receives the result to show to the member."
        section="3.4"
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
              <pre className="ptf-code">{JSON.stringify(EXAMPLE, null, 2)}</pre>
            </Card>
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
