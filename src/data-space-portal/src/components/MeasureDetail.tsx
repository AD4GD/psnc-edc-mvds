import { useState, type ReactNode } from "react";
import { useAction, useHub } from "../api/apiContext";
import type { Measure } from "../api/types";
import { hasFunction, useSession } from "../auth/authContext";
import { useProfile } from "../profile/profileContext";
import { DeadlineBadge, MeasureBadge } from "./badges";
import { FUNCTION_LABELS, MEASURE_LABELS, formatDate, formatDateTime, isOverdue } from "./format";
import { Table } from "./Table";
import { Card, ErrorText, Field, KeyValues, Notice, ReasonDialog, Timing } from "./ui";

type Dialog = null | "lift" | "remedied" | "escalated" | "exclude" | "notExclude" | "upheld" | "dismissed";

const EFFECTS: Record<Measure["type"], string> = {
  warning: "A period to remedy the breach.",
  suspension: "Credentials suspended and no new agreements.",
  exclusion: "Credentials revoked and removal from the participant directory.",
};

/** A measure of 3.7 with its statements, for the participant concerned or the governing authority. */
export function MeasureDetail({ measure: m, viewer }: { measure: Measure; viewer: "participant" | "authority" }) {
  const hub = useHub();
  const session = useSession();
  const profile = useProfile();
  const action = useAction();
  const [statement, setStatement] = useState("");
  const [grounds, setGrounds] = useState("");
  const [dialog, setDialog] = useState<Dialog>(null);
  const admission = hasFunction(session, "admission");
  const steering = hasFunction(session, "steering");
  const open = m.state === "open" || m.state === "hearing";
  const appealable =
    viewer === "participant" &&
    !m.appeal &&
    m.appealDueBy &&
    !isOverdue(m.appealDueBy) &&
    ((m.type === "suspension" && (m.state === "open" || m.state === "lifted")) || (m.type === "exclusion" && m.state === "excluded"));

  const close = () => {
    action.clearError();
    setDialog(null);
  };
  const confirm = (fn: (reason: string) => Promise<unknown>) => async (reason: string) => {
    if (await action.run(() => fn(reason))) setDialog(null);
  };

  return (
    <>
      <Card title={`${MEASURE_LABELS[m.type]}: ${m.participantName}`} actions={<MeasureBadge measure={m} />} tone={open ? (m.type === "warning" ? "warning" : "danger") : undefined}>
        <KeyValues
          rows={[
            ["Breach", m.breach],
            ["Effect", EFFECTS[m.type] + (m.emergency ? " Emergency suspension with immediate effect." : "")],
            ["Decided by", FUNCTION_LABELS[m.decidedBy]],
            ["Recorded by", m.createdBy],
            ["Decided on", formatDateTime(m.createdAt)],
            ["Participant notified", m.notifiedAt ? formatDateTime(m.notifiedAt) : "Not yet"],
            ...(m.remedyUntil ? [["Remedy by", formatDate(m.remedyUntil)] as [string, string]] : []),
            ...(m.remedyUntil && m.state === "open" ? [["Time left", <DeadlineBadge key="r" due={m.remedyUntil} label="Remedy" />] as [string, ReactNode]] : []),
            ...(m.appealDueBy ? [["Appeal possible until", formatDate(m.appealDueBy)] as [string, string]] : []),
            ...(m.closedAt
              ? [
                  ["Closed", formatDateTime(m.closedAt)] as [string, string],
                  ["Outcome", m.outcome ?? "—"] as [string, string],
                ]
              : []),
          ]}
        />
      </Card>

      <Card title={m.type === "exclusion" ? "Hearing" : "Statements"}>
        {m.type === "exclusion" && m.state === "hearing" && (
          <Notice>
            The governing authority hears the participant before an exclusion. The steering function decides after the participant's
            statement, or once <Timing value={profile.timing.remedyPeriod} /> have passed since the notice without one.
          </Notice>
        )}
        <Table
          rows={m.statements.map((s, i) => ({ ...s, key: String(i) }))}
          rowKey={(s) => s.key}
          empty="No statement yet."
          columns={[
            { header: "Date", cell: (s) => formatDateTime(s.at) },
            { header: "From", cell: (s) => (s.by === "participant" ? "Participant" : "Governing authority") },
            { header: "Author", cell: (s) => s.author },
            { header: "Statement", cell: (s) => s.text },
          ]}
        />
        {open && (
          <div className="ptf-stack" style={{ marginTop: 12 }}>
            <Field label={viewer === "participant" ? (m.type === "warning" ? "How the breach is being remedied" : "Your statement") : "Statement of the governing authority"} required>
              <textarea rows={3} value={statement} onChange={(e) => setStatement(e.target.value)} />
            </Field>
            <div>
              <button
                className="btn btn-secondary"
                disabled={action.busy || !statement.trim()}
                onClick={async () => {
                  if (await action.run(() => hub.addStatement(m.id, { text: statement.trim() }))) setStatement("");
                }}
              >
                Add the statement
              </button>
            </div>
          </div>
        )}
      </Card>

      {(m.appeal || appealable) && (
        <Card title="Appeal" tone={m.appeal && !m.appeal.outcome ? "info" : undefined}>
          {m.appeal ? (
            <KeyValues
              rows={[
                ["Grounds", m.appeal.grounds],
                ["Filed", formatDateTime(m.appeal.filedAt)],
                ["Outcome", m.appeal.outcome ? (m.appeal.outcome === "upheld" ? "Upheld" : "Dismissed") : "Pending with the steering function"],
                ...(m.appeal.outcome
                  ? [
                      ["Reason", m.appeal.reason ?? "—"] as [string, string],
                      ["Decided on", formatDateTime(m.appeal.decidedAt)] as [string, string],
                    ]
                  : []),
              ]}
            />
          ) : (
            <div className="ptf-stack">
              <p>You may appeal a suspension or an exclusion to the steering function within <Timing value={profile.timing.appealPeriod} />.</p>
              <Field label="Grounds of the appeal" required>
                <textarea rows={4} value={grounds} onChange={(e) => setGrounds(e.target.value)} />
              </Field>
              <div>
                <button className="btn btn-primary" disabled={action.busy || !grounds.trim()} onClick={() => action.run(() => hub.fileAppeal(m.id, { grounds: grounds.trim() }))}>
                  File the appeal
                </button>
              </div>
            </div>
          )}
        </Card>
      )}

      {viewer === "authority" && (
        <Card title="Decisions">
          <div className="ptf-actions">
            {m.type === "warning" && m.state === "open" && (
              <>
                <button className="btn btn-approve" disabled={!admission} onClick={() => setDialog("remedied")}>
                  Close as remedied
                </button>
                <button className="btn btn-secondary" disabled={!admission} onClick={() => setDialog("escalated")}>
                  Close as not remedied
                </button>
              </>
            )}
            {m.type === "suspension" && m.state === "open" && (
              <button className="btn btn-approve" disabled={!admission} onClick={() => setDialog("lift")}>
                Lift the suspension
              </button>
            )}
            {m.type === "exclusion" && m.state === "hearing" && (
              <>
                <button className="btn btn-danger" disabled={!steering} onClick={() => setDialog("exclude")}>
                  Exclude the participant
                </button>
                <button className="btn btn-secondary" disabled={!steering} onClick={() => setDialog("notExclude")}>
                  Decide not to exclude
                </button>
              </>
            )}
            {m.appeal && !m.appeal.outcome && (
              <>
                <button className="btn btn-approve" disabled={!steering} onClick={() => setDialog("upheld")}>
                  Uphold the appeal
                </button>
                <button className="btn btn-secondary" disabled={!steering} onClick={() => setDialog("dismissed")}>
                  Dismiss the appeal
                </button>
              </>
            )}
          </div>
          <p className="ptf-muted" style={{ marginTop: 10 }}>
            Warnings and suspensions are decided by the admission function; exclusions and appeals by the steering function.
          </p>
        </Card>
      )}
      <ErrorText error={dialog ? null : action.error} />

      {dialog === "lift" && (
        <ReasonDialog title="Lift the suspension" confirmLabel="Lift" busy={action.busy} error={action.error} onClose={close} onConfirm={confirm((reason) => hub.liftSuspension(m.id, { reason }))} description="The suspended credentials are reinstated in the status list." />
      )}
      {(dialog === "remedied" || dialog === "escalated") && (
        <ReasonDialog
          title={dialog === "remedied" ? "Close the warning as remedied" : "Close the warning as not remedied"}
          description={dialog === "escalated" ? "An unremedied breach may lead to a suspension, which you then apply from the participant page." : undefined}
          confirmLabel="Close the warning"
          optional
          busy={action.busy}
          error={action.error}
          onClose={close}
          onConfirm={confirm((reason) => hub.closeWarning(m.id, { outcome: dialog, reason }))}
        />
      )}
      {(dialog === "exclude" || dialog === "notExclude") && (
        <ReasonDialog
          title={dialog === "exclude" ? "Exclude the participant" : "Decide not to exclude"}
          description={dialog === "exclude" ? "All credentials of the participant are revoked and it is removed from the directory. The participant may appeal." : undefined}
          confirmLabel={dialog === "exclude" ? "Exclude" : "Record the decision"}
          tone={dialog === "exclude" ? "danger" : "primary"}
          busy={action.busy}
          error={action.error}
          onClose={close}
          onConfirm={confirm((reason) => hub.decideExclusion(m.id, { exclude: dialog === "exclude", reason }))}
        />
      )}
      {(dialog === "upheld" || dialog === "dismissed") && (
        <ReasonDialog
          title={dialog === "upheld" ? "Uphold the appeal" : "Dismiss the appeal"}
          description={dialog === "upheld" ? (m.type === "suspension" ? "The suspension is lifted." : "The participant is readmitted and receives a new MembershipCredential.") : undefined}
          confirmLabel="Record the decision"
          busy={action.busy}
          error={action.error}
          onClose={close}
          onConfirm={confirm((reason) => hub.decideAppeal(m.id, { outcome: dialog, reason }))}
        />
      )}
    </>
  );
}
