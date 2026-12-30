import type { Application, OnboardingStage } from "../api/types";
import { ONBOARDING_STEPS, formatDate, stageIndex } from "./format";
import { Badge, Icon } from "./ui";

function stepDate(app: Application, stage: string): string | undefined {
  switch (stage) {
    case "application":
      return app.agreement?.acceptedAt;
    case "verification":
      return app.checks.filter((c) => c.id !== "didControl").every((c) => c.status !== "pending") ? app.checks[0].checkedAt : undefined;
    case "decision":
      return app.decision?.decidedAt;
    case "setup":
      return app.didVerifiedAt;
    case "testing":
      return app.conformance?.passed ? app.conformance.ranAt : undefined;
    case "active":
      return app.activatedAt;
    default:
      return undefined;
  }
}

const ACTOR: Partial<Record<OnboardingStage, string>> = {
  application: "the applicant",
  verification: "the issuer",
  decision: "the admission function",
  setup: "the applicant",
  issuance: "the issuer",
  testing: "the applicant",
};

/** The seven steps of the onboarding procedure as a task list with the state of each step. */
export function OnboardingTimeline({ app, perspective }: { app: Application; perspective?: "applicant" }) {
  const rejected = app.stage === "rejected";
  const current = rejected ? stageIndex("decision") : stageIndex(app.stage);
  const community = app.source.kind === "community";

  return (
    <ol className="ptf-tasks">
      {ONBOARDING_STEPS.map((step, i) => {
        const state = rejected && i === current ? "failed" : i < current || app.stage === "active" ? "done" : i === current ? "current" : "todo";
        const date = stepDate(app, step.stage);
        let detail = step.detail;
        if (community && step.stage === "application") detail = `Submitted with the signed agreement by ${app.source.kind === "community" ? app.source.communityName : "the community"}.`;
        if (rejected && step.stage === "decision") detail = app.decision?.reason ?? "";
        const actor = ACTOR[step.stage];
        const yours = perspective === "applicant" && actor === "the applicant";

        let status;
        if (state === "done") status = <span className="ptf-task-status">{date ? `Completed ${formatDate(date)}` : "Completed"}</span>;
        else if (state === "failed") status = <span className="ptf-task-status"><Badge tone="danger">Rejected</Badge></span>;
        else if (state === "current")
          status = <span className="ptf-task-status"><Badge tone={yours ? "info" : "neutral"}>{yours ? "To do" : `With ${actor}`}</Badge></span>;
        else status = <span className="ptf-task-status muted">Cannot start yet</span>;

        return (
          <li key={step.stage} className={`ptf-task ${state}`}>
            <span className="ptf-task-marker">{state === "done" ? <Icon name="check" /> : state === "failed" ? <Icon name="close" /> : i + 1}</span>
            <span className="ptf-task-name">{step.title}</span>
            {status}
            {(state === "current" || state === "failed") && <span className="ptf-task-detail">{detail}</span>}
          </li>
        );
      })}
    </ol>
  );
}
