import type { Application, AppointmentStatus, CheckStatus, Credential, Measure, OnboardingStage, ParticipantStatus, RequestStatus } from "../api/types";
import { Badge, type Tone } from "./ui";
import {
  MEASURE_LABELS,
  MEASURE_STATE_LABELS,
  PARTICIPANT_STATUS_LABELS,
  STAGE_LABELS,
  credentialDisplayStatus,
  daysUntil,
} from "./format";

const STAGE_TONES: Record<OnboardingStage, Tone> = {
  application: "neutral",
  verification: "info",
  decision: "warning",
  setup: "info",
  issuance: "info",
  testing: "info",
  active: "success",
  rejected: "danger",
  cancelled: "neutral",
};

export function StageBadge({ stage }: { stage: OnboardingStage }) {
  return <Badge tone={STAGE_TONES[stage]}>{STAGE_LABELS[stage]}</Badge>;
}

const PARTICIPANT_TONES: Record<ParticipantStatus, Tone> = {
  onboarding: "info",
  active: "success",
  suspended: "danger",
  withdrawing: "warning",
  withdrawn: "neutral",
  excluded: "danger",
};

export function ParticipantStatusBadge({ status }: { status: ParticipantStatus }) {
  return <Badge tone={PARTICIPANT_TONES[status]}>{PARTICIPANT_STATUS_LABELS[status]}</Badge>;
}

export function CredentialStatusBadge({ credential }: { credential: Credential }) {
  const status = credentialDisplayStatus(credential);
  switch (status) {
    case "valid":
      return <Badge tone="success">Valid</Badge>;
    case "expiring":
      return <Badge tone="warning">Expires in {daysUntil(credential.validUntil)} days</Badge>;
    case "suspended":
      return <Badge tone="danger">Suspended</Badge>;
    case "revoked":
      return <Badge tone="danger">Revoked</Badge>;
    case "expired":
      return <Badge tone="neutral">Expired</Badge>;
  }
}

export function CheckBadge({ status }: { status: CheckStatus }) {
  if (status === "passed") return <Badge tone="success">Passed</Badge>;
  if (status === "failed") return <Badge tone="danger">Failed</Badge>;
  return <Badge tone="neutral">Pending</Badge>;
}

export function RequestBadge({ status }: { status: RequestStatus }) {
  if (status === "approved") return <Badge tone="success">Approved</Badge>;
  if (status === "rejected") return <Badge tone="danger">Rejected</Badge>;
  return <Badge tone="warning">Pending</Badge>;
}

export function MeasureBadge({ measure }: { measure: Measure }) {
  const open = measure.state === "open" || measure.state === "hearing";
  const tone: Tone = !open ? "neutral" : measure.type === "warning" ? "warning" : "danger";
  return (
    <Badge tone={tone}>
      {MEASURE_LABELS[measure.type]} · {MEASURE_STATE_LABELS[measure.state]}
    </Badge>
  );
}

export function AppointmentBadge({ status }: { status: AppointmentStatus }) {
  if (status === "active") return <Badge tone="success">Active</Badge>;
  if (status === "suspended") return <Badge tone="warning">Suspended</Badge>;
  return <Badge tone="neutral">Ended</Badge>;
}

export function SourceBadge({ app }: { app: Application }) {
  return <>{app.source.kind === "community" ? app.source.communityName : "Portal"}</>;
}

/** Plain text while there is time; marked only when the deadline is close or passed. */
export function DeadlineBadge({ due, label = "Due" }: { due?: string; label?: string }) {
  if (!due) return null;
  const d = daysUntil(due);
  const text = d < 0 ? `Overdue by ${-d} days` : d === 0 ? `${label} today` : `${label} in ${d} days`;
  if (d > 2) return <span className="ptf-muted">{text}</span>;
  const tone: Tone = d < 0 ? "danger" : "warning";
  return <Badge tone={tone}>{text}</Badge>;
}
