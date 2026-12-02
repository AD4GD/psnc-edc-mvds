import { useState } from "react";
import { useParams } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import { useSession } from "../../auth/authContext";
import { ApplicantCard, DecisionCard, SetupCard } from "../../components/ApplicationSummary";
import { ChecksList } from "../../components/ChecksList";
import { CredentialCard } from "../../components/CredentialCard";
import { formatDateTime } from "../../components/format";
import { OnboardingTimeline } from "../../components/OnboardingTimeline";
import { Card, ErrorText, PageHeader, QueryView, ReasonDialog } from "../../components/ui";

export function CommunityMemberPage() {
  const { applicationId = "" } = useParams();
  const session = useSession();
  const hub = useHub();
  const action = useAction();
  const [departing, setDeparting] = useState(false);
  const app = useQuery((h) => h.getApplication(applicationId), [applicationId]);
  const participantId = app.data?.participantId ?? "";
  const participant = useQuery((h) => (participantId ? h.getParticipant(participantId) : Promise.resolve(null)), [participantId]);
  const credentials = useQuery((h) => (participantId ? h.listCredentials({ holderId: participantId }) : Promise.resolve(null)), [participantId]);
  const communityId = session?.communityId ?? "";
  const canDepart = participant.data && ["active", "suspended", "withdrawing"].includes(participant.data.status);

  return (
    <div className="page ptf-wide">
      <QueryView query={app}>
        {(a) => (
          <>
            <PageHeader
              title={a.applicant.legalName}
              back={{ to: "/community/members", label: "Members" }}
              section="3.4"
              actions={
                canDepart && (
                  <button className="btn btn-secondary" onClick={() => setDeparting(true)}>
                    Report that the member left
                  </button>
                )
              }
            />
            {a.stage === "testing" && (
              <Card title="Conformance test" tone="info">
                <p>
                  The MembershipCredential has been issued. Run the onboarding conformance test against the member's connector and wallet to activate it.
                </p>
                {a.conformance && !a.conformance.passed && <p>The last test failed on {formatDateTime(a.conformance.ranAt)}.</p>}
                <button className="btn btn-primary" disabled={action.busy} onClick={() => action.run(() => hub.runApplicationConformanceTest(a.id))}>
                  Run the test
                </button>
              </Card>
            )}
            <div className="ptf-grid-2">
              <Card title="Onboarding">
                <OnboardingTimeline app={a} />
              </Card>
              <div className="ptf-stack">
                <DecisionCard app={a} />
                <SetupCard app={a} />
              </div>
            </div>
            <div style={{ marginTop: 16 }}>
              <ApplicantCard app={a} />
              <Card title="Admission checks">
                <p>Your community is accountable for the checks it confirms. The issuer repeats the checks the profile specifies.</p>
                <ChecksList app={a} />
              </Card>
              {credentials.data?.items
                .filter((c) => c.type === "MembershipCredential")
                .map((c) => (
                  <CredentialCard key={c.id} credential={c} />
                ))}
            </div>
            <ErrorText error={departing ? null : action.error} />
            {departing && participantId && (
              <ReasonDialog
                title="Report that the member left the community"
                description="The issuer revokes the member's credential and the member is removed from the directory. The member may then apply again directly or through another community."
                confirmLabel="Report the departure"
                tone="danger"
                optional
                busy={action.busy}
                error={action.error}
                onClose={() => {
                  action.clearError();
                  setDeparting(false);
                }}
                onConfirm={async (reason) => {
                  if (await action.run(() => hub.reportDeparture(communityId, participantId, { reason }))) setDeparting(false);
                }}
              />
            )}
          </>
        )}
      </QueryView>
    </div>
  );
}
