import { useState, type ReactNode } from "react";
import type { Action } from "../api/apiContext";
import type { DidChallenge } from "../api/types";
import { useMock } from "../auth/authContext";
import { formatDateTime } from "./format";
import { Field } from "./ui";

function fakeJws(challenge: DidChallenge): string {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `${b64({ alg: "EdDSA", kid: `${challenge.did}#key-1`, typ: "JWT" })}.${b64({ iss: challenge.did, aud: challenge.audience, nonce: challenge.challenge })}.c2lnbmF0dXJlLW9mLXRoZS1tb2NrLWtleQ`;
}

/** Requests a challenge for a DID and takes its signature, which proves control of the DID (3.2). */
export function SignedChallenge({
  request,
  value,
  onChange,
  action,
  children,
}: {
  request: () => Promise<DidChallenge>;
  value: string;
  onChange: (jws: string) => void;
  action: Action;
  children?: ReactNode;
}) {
  const mock = useMock();
  const [challenge, setChallenge] = useState<DidChallenge | null>(null);

  const renew = () =>
    action.run(async () => {
      setChallenge(await request());
      onChange("");
    });

  if (!challenge) {
    return (
      <div>
        <button className="btn btn-secondary" disabled={action.busy} onClick={renew}>
          Request a challenge
        </button>
      </div>
    );
  }
  return (
    <div className="ptf-stack">
      <pre className="ptf-code">{JSON.stringify({ iss: challenge.did, aud: challenge.audience, nonce: challenge.challenge, exp: challenge.expiresAt }, null, 2)}</pre>
      <p className="ptf-muted">The challenge expires at {formatDateTime(challenge.expiresAt)}.</p>
      <Field
        label="Signed challenge (JWS)"
        required
        info="Sign the challenge with a private key whose public key is listed in your DID document, and paste the result as a compact JWS (header.payload.signature)."
      >
        <textarea rows={4} value={value} onChange={(e) => onChange(e.target.value)} placeholder="eyJhbGciOi..." />
      </Field>
      <div className="ptf-actions">
        {mock && (
          <button className="btn btn-secondary" onClick={() => onChange(fakeJws(challenge))}>
            Sign with a mock key
          </button>
        )}
        <button className="btn btn-secondary" disabled={action.busy} onClick={renew}>
          Request a new challenge
        </button>
        {children}
      </div>
    </div>
  );
}
