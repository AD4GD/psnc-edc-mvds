import type { Application } from "../api/types";
import { ONBOARDING_STEPS, formatDate, stageIndex } from "./format";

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

/** The seven steps of 3.3, with the application's position among them. */
export function OnboardingTimeline({ app }: { app: Application }) {
  const rejected = app.stage === "rejected";
  const current = rejected ? stageIndex("decision") : stageIndex(app.stage);
  const community = app.source.kind === "community";

  return (
    <ol className="ptf-timeline">
      {ONBOARDING_STEPS.map((step, i) => {
        const state = rejected && i === current ? "failed" : i < current || app.stage === "active" ? "done" : i === current ? "current" : "todo";
        const date = stepDate(app, step.stage);
        let detail = step.detail;
        if (community && step.stage === "application") detail = `Submitted with the signed agreement by ${app.source.kind === "community" ? app.source.communityName : "the community"}.`;
        if (rejected && step.stage === "decision") detail = app.decision?.reason ?? "";
        const stateText =
          state === "done" ? (date ? `Completed ${formatDate(date)}` : "Completed") : state === "current" ? "Current step" : state === "failed" ? "Rejected" : null;
        return (
          <li key={step.stage} className={state}>
            <span className="ptf-timeline-dot" aria-hidden="true" />
            <div>
              <div className="ptf-timeline-title">
                {i + 1}. {step.title}
              </div>
              {stateText && <div className="ptf-timeline-state">{stateText}</div>}
              {(state === "current" || state === "failed" || state === "todo") && <div className="ptf-timeline-detail">{detail}</div>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
