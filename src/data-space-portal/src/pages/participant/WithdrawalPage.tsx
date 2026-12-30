import { useState } from "react";
import { useAction, useHub } from "../../api/apiContext";
import { dateInputToIso, formatDate, todayPlusDays } from "../../components/format";
import { Card, ErrorText, Field, KeyValues, Notice, PageHeader, QueryView, RequiredMark, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

export function WithdrawalPage() {
  const { participant } = useOwnParticipant();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const notice = profile.timing.withdrawalNotice.value;
  const [earliest] = useState(() => todayPlusDays(notice));
  const [date, setDate] = useState(earliest);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);

  return (
    <div className="page">
      <PageHeader title="Withdrawal" subtitle="A participant may withdraw from the data space at any time, with notice." />
      <QueryView query={participant}>
        {(p) =>
          p.status === "withdrawing" && p.withdrawal ? (
            <Card title="Withdrawal pending" tone="warning">
              <KeyValues
                rows={[
                  ["Requested", formatDate(p.withdrawal.requestedAt)],
                  ["Takes effect", formatDate(p.withdrawal.effectiveAt)],
                  ["Reason", p.withdrawal.reason ?? "—"],
                ]}
              />
              <ErrorText error={action.error} />
              <div style={{ marginTop: 12 }}>
                <button className="btn btn-secondary" disabled={action.busy} onClick={() => action.run(() => hub.cancelWithdrawal(p.id))}>
                  Cancel the withdrawal
                </button>
              </div>
            </Card>
          ) : p.status === "active" || p.status === "suspended" ? (
            <Card title="Withdraw from the data space">
              <Notice tone="warning" title="What happens">
                On the effective date, all your credentials are revoked and you are removed from the participant directory. Agreements already concluded remain
                binding for their term unless both parties agree to terminate them, except those based on an access authorization, which end at once.
              </Notice>
              <p>
                The withdrawal notice is <Timing value={profile.timing.withdrawalNotice} />. To give up a single role instead, relinquish it on the overview.
              </p>
              <div className="ptf-form-grid ptf-form-grid-2">
                <Field label="Effective date" required hint={`At the earliest ${formatDate(dateInputToIso(earliest))}.`}>
                  <input type="date" min={earliest} value={date} onChange={(e) => setDate(e.target.value)} />
                </Field>
                <Field label="Reason" wide>
                  <input value={reason} onChange={(e) => setReason(e.target.value)} />
                </Field>
              </div>
              <label className="ptf-check" style={{ marginTop: 12 }}>
                <input type="checkbox" aria-required checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                <span>
                  I confirm the withdrawal of {p.legalName} from the data space.
                  <RequiredMark />
                </span>
              </label>
              <ErrorText error={action.error} />
              <div style={{ marginTop: 12 }}>
                <button
                  className="btn btn-danger"
                  disabled={!confirmed || action.busy || date < earliest}
                  onClick={() => action.run(() => hub.requestWithdrawal(p.id, { effectiveAt: dateInputToIso(date), reason: reason.trim() || undefined }))}
                >
                  Give notice of withdrawal
                </button>
              </div>
            </Card>
          ) : (
            <Notice>The participant is {p.status}; there is nothing to withdraw from.</Notice>
          )
        }
      </QueryView>
    </div>
  );
}
