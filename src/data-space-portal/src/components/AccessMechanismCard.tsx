import { useState } from "react";
import { useAction, useHub } from "../api/apiContext";
import type { AccessMechanism, Participant } from "../api/types";
import { mechanismOf } from "../profile/accessMechanism";
import { useProfile } from "../profile/profileContext";
import { Card, ErrorText, Notice, Radio } from "./ui";

const MECHANISMS: Record<AccessMechanism, { label: string; hint: string }> = {
  policy: {
    label: "Policy",
    hint: "For each approval, your policy management publishes an additional offer that only the holder can see and negotiate, and removes it when the authorization ends. Your connector concludes no agreement for the offer that marks the offering as available on request.",
  },
  registry: {
    label: "Registry",
    hint: "Your own authorization registry records each approval, and your connector queries the registry during negotiation and when a transfer starts.",
  },
  credential: {
    label: "Credential",
    hint: "An appointed issuer issues an AccessAuthorizationCredential into the holder's wallet, and your connector verifies it during negotiation and when a transfer starts.",
  },
};

/** The one mechanism a provider uses for all its offerings available on request (P28). */
export function AccessMechanismCard({ participant }: { participant: Participant }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const [choice, setChoice] = useState<AccessMechanism | null>(null);
  const permitted = profile.accessAuthorization.mechanisms;
  const current = mechanismOf(profile, participant);
  const selected = choice ?? current;

  return (
    <Card title="How your decisions take effect">
      {permitted.length === 1 ? (
        <p>
          The profile permits one mechanism, {MECHANISMS[permitted[0]].label.toLowerCase()}. {MECHANISMS[permitted[0]].hint}
        </p>
      ) : (
        <>
          <p>
            One mechanism applies to all your offerings available on request. It cannot be changed while authorizations are in force or about to take effect.
          </p>
          {!current && <Notice tone="warning">Choose a mechanism before you approve a request.</Notice>}
          <div className="ptf-stack">
            {permitted.map((m) => (
              <Radio key={m} name="access-mechanism" checked={selected === m} onChange={() => setChoice(m)} label={MECHANISMS[m].label} hint={MECHANISMS[m].hint} />
            ))}
          </div>
          <ErrorText error={action.error} />
          <div className="ptf-actions" style={{ marginTop: 12 }}>
            <button
              className="btn btn-primary"
              disabled={action.busy || !selected || selected === current}
              onClick={async () => {
                if (selected && (await action.run(() => hub.setAccessMechanism(participant.id, { mechanism: selected })))) setChoice(null);
              }}
            >
              {action.busy ? "Saving…" : "Save"}
            </button>
          </div>
        </>
      )}
    </Card>
  );
}
