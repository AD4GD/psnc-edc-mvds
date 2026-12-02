import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Application } from "../../api/types";
import { hasFunction, useSession } from "../../auth/authContext";
import { ApplicantCard, DecisionCard, SetupCard } from "../../components/ApplicationSummary";
import { DeadlineBadge } from "../../components/badges";
import { ChecksList } from "../../components/ChecksList";
import { formatDate, roleLabel } from "../../components/format";
import { OnboardingTimeline } from "../../components/OnboardingTimeline";
import { Card, ErrorText, Notice, PageHeader, QueryView, ReasonDialog } from "../../components/ui";

function DecisionPanel({ app }: { app: Application }) {
  const hub = useHub();
  const session = useSession();
  const action = useAction();
  const [dialog, setDialog] = useState<"approve" | "reject" | null>(null);
  const admission = hasFunction(session, "admission");
  const open = ["application", "verification", "decision"].includes(app.stage);
  const blocking = app.checks.filter((c) => c.id !== "didControl" && c.status !== "passed");
  const appointed = app.applicant.requestedRoles.filter((r) => r !== "participant");
  if (!open) return null;

  return (
    <Card title="Admission decision" tone="info" actions={app.decisionDueAt && <DeadlineBadge due={app.decisionDueAt} />}>
      {!admission && <Notice tone="warning">Individual admissions are decided by the admission function.</Notice>}
      <p>
        {app.decisionDueAt ? `The decision should be made by ${formatDate(app.decisionDueAt)}.` : "The application is not complete yet."}{" "}
        {blocking.length > 0
          ? `Approval needs the issuer to pass ${blocking.length} more check${blocking.length > 1 ? "s" : ""}; a rejection is possible at any time.`
          : "The issuer has passed the first three admission checks."}
      </p>
      {appointed.length > 0 && (
        <p>
          The applicant also asks for {appointed.map(roleLabel).join(", ")}. These roles require a separate written appointment by the steering function after
          admission.
        </p>
      )}
      <ErrorText error={dialog ? null : action.error} />
      <div className="ptf-actions">
        <button className="btn btn-approve" disabled={!admission || blocking.length > 0} onClick={() => setDialog("approve")}>
          Approve
        </button>
        <button className="btn btn-reject" disabled={!admission} onClick={() => setDialog("reject")}>
          Reject
        </button>
      </div>
      {dialog && (
        <ReasonDialog
          title={dialog === "approve" ? `Approve ${app.applicant.legalName}` : `Reject ${app.applicant.legalName}`}
          description={
            dialog === "approve"
              ? "The applicant proceeds to set-up: it sets up a connector and a wallet or engages a hosting provider, and proves control of its DID."
              : "The applicant sees the decision and its reason."
          }
          label={dialog === "approve" ? "Note" : "Reason for the rejection"}
          optional={dialog === "approve"}
          confirmLabel={dialog === "approve" ? "Approve" : "Reject"}
          tone={dialog === "approve" ? "primary" : "danger"}
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setDialog(null);
          }}
          onConfirm={async (reason) => {
            const ok = await action.run(() => hub.decideApplication(app.id, { outcome: dialog === "approve" ? "approved" : "rejected", reason: reason || undefined }));
            if (ok) setDialog(null);
          }}
        />
      )}
    </Card>
  );
}

export function AuthorityApplicationPage() {
  const { applicationId = "" } = useParams();
  const app = useQuery((hub) => hub.getApplication(applicationId), [applicationId]);

  return (
    <div className="page ptf-wide">
      <QueryView query={app}>
        {(a) => (
          <>
            <PageHeader title={a.applicant.legalName} subtitle={`Application ${a.reference}`} back={{ to: "/authority/applications", label: "Applications" }} section="3.3" />
            {a.participantId && a.stage !== "rejected" && (
              <Notice>
                {a.stage === "active" ? "The applicant is an active participant." : "Approved; the onboarding continues with set-up, issuance and testing."}{" "}
                <Link to={`/authority/participants/${a.participantId}`}>Open the participant</Link>
              </Notice>
            )}
            <div className="ptf-grid-2">
              <div className="ptf-stack">
                <DecisionPanel app={a} />
                <Card title="Admission checks (recorded by the issuer)">
                  <ChecksList app={a} />
                </Card>
              </div>
              <div className="ptf-stack">
                <Card title="Onboarding">
                  <OnboardingTimeline app={a} />
                </Card>
                <DecisionCard app={a} />
              </div>
            </div>
            <div style={{ marginTop: 16 }}>
              <ApplicantCard app={a} />
              <SetupCard app={a} />
            </div>
          </>
        )}
      </QueryView>
    </div>
  );
}
