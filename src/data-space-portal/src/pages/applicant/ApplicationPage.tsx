import { Link } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { Application } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { ApplicantCard, DecisionCard, SetupCard } from "../../components/ApplicationSummary";
import { DeadlineBadge, StageBadge } from "../../components/badges";
import { ChecksList } from "../../components/ChecksList";
import { formatDate } from "../../components/format";
import { OnboardingTimeline } from "../../components/OnboardingTimeline";
import { Card, Notice, PageHeader, QueryView } from "../../components/ui";
import { AgreementPanel, ConformancePanel, DidProofPanel, SetupPanel } from "./panels";

function CurrentStep({ app }: { app: Application }) {
  switch (app.stage) {
    case "application":
      return app.agreement ? (
        <Notice>Waiting for the confirmation of your email address.</Notice>
      ) : (
        <AgreementPanel app={app} />
      );
    case "verification":
      return (
        <Card title="The issuer is verifying your application" tone="info">
          <p>
            The issuer checks the register entry, your authority to act for the applicant and the signed agreement. The admission function decides by{" "}
            <strong>{formatDate(app.decisionDueAt)}</strong> <DeadlineBadge due={app.decisionDueAt} label="Decision" />.
          </p>
        </Card>
      );
    case "decision":
      return (
        <Card title="Waiting for the admission decision" tone="info">
          <p>
            The verification is complete. The admission function decides by <strong>{formatDate(app.decisionDueAt)}</strong>{" "}
            <DeadlineBadge due={app.decisionDueAt} label="Decision" />.
          </p>
        </Card>
      );
    case "rejected":
      return (
        <Card title="The application was rejected" tone="danger">
          <p>
            <strong>Reason:</strong> {app.decision?.reason}
          </p>
          <p>You may apply again once the reason no longer applies.</p>
        </Card>
      );
    case "setup":
      return (
        <>
          <SetupPanel app={app} />
          <DidProofPanel app={app} />
        </>
      );
    case "issuance":
      return (
        <Card title="The issuer is issuing your MembershipCredential" tone="info">
          <p>Control of your DID is proven. The issuer issues the MembershipCredential into your wallet.</p>
        </Card>
      );
    case "testing":
      return <ConformancePanel app={app} />;
    case "active":
      return (
        <Card title="You are a participant" tone="success">
          <p>The conformance test passed and you are listed in the participant directory.</p>
          <Link className="btn btn-primary" to="/participant">
            Go to the participant overview
          </Link>
        </Card>
      );
    default:
      return null;
  }
}

export function ApplicationPage() {
  const session = useSession();
  const id = session?.applicationId ?? "";
  const app = useQuery((hub) => hub.getApplication(id), [id]);

  if (!id) return <Notice tone="warning">Your account is not linked to an application.</Notice>;

  return (
    <div className="page ptf-wide">
      <QueryView query={app}>
        {(a) => (
          <>
            <PageHeader
              title="Your application"
              subtitle={`${a.applicant.legalName} · reference ${a.reference}`}
              status={<StageBadge stage={a.stage} />}
              section="3.3"
            />
            <div className="ptf-grid-2">
              <Card title="Onboarding">
                <OnboardingTimeline app={a} />
              </Card>
              <div className="ptf-stack">
                <CurrentStep app={a} />
                <DecisionCard app={a} />
              </div>
            </div>
            <div style={{ marginTop: 16 }}>
              <ApplicantCard app={a} />
              <SetupCard app={a} />
              <Card title="Admission checks">
                <ChecksList app={a} />
              </Card>
            </div>
          </>
        )}
      </QueryView>
    </div>
  );
}
