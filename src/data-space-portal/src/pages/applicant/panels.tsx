import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Application, ConformanceResult, DidChallenge } from "../../api/types";
import { useMock } from "../../auth/authContext";
import { ConformanceChecks, ConformanceOutcome } from "../../components/Conformance";
import { formatDateTime } from "../../components/format";
import { Card, ErrorText, Field, Mono, Notice, QueryView, Radio } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function AgreementPanel({ app }: { app: Application }) {
  const hub = useHub();
  const action = useAction();
  const agreement = useQuery((h) => h.getAccessionAgreement(), []);
  const [signedBy, setSignedBy] = useState(app.applicant.contact.name);
  const [file, setFile] = useState("");
  const [registerAuthority, setRegisterAuthority] = useState(false);
  const [read, setRead] = useState(false);
  const substantial = app.requiredAssurance === "substantial";

  return (
    <Card title="Accept the accession agreement" tone="info">
      <QueryView query={agreement}>
        {(a) => (
          <div className="ptf-stack">
            <p>
              The accession agreement binds the participant to PTF and the profile, including the obligations of participants and the measures for breaches.
              Version {a.version}.
            </p>
            <div className="ptf-agreement">
              <strong>{a.title}</strong>
              {a.text.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
            </div>
            <Field label="Signed by (name of the authorised representative)">
              <input value={signedBy} onChange={(e) => setSignedBy(e.target.value)} />
            </Field>
            {substantial && (
              <Notice tone="warning" title="Substantial assurance">
                <p>Your application requires the substantial level. Upload the agreement with a qualified electronic signature, or state that the register lists you as a representative.</p>
                <Field label="Agreement with a qualified electronic signature (PDF or PAdES)">
                  <input type="file" accept=".pdf,.p7s" onChange={(e) => setFile(e.target.files?.[0]?.name ?? "")} />
                </Field>
                <label className="ptf-check" style={{ marginTop: 8 }}>
                  <input type="checkbox" checked={registerAuthority} onChange={(e) => setRegisterAuthority(e.target.checked)} />
                  <span>The register lists me as a representative of the applicant.</span>
                </label>
              </Notice>
            )}
            <label className="ptf-check">
              <input type="checkbox" checked={read} onChange={(e) => setRead(e.target.checked)} />
              <span>On behalf of {app.applicant.legalName}, I accept the accession agreement.</span>
            </label>
            <ErrorText error={action.error} />
            <div>
              <button
                className="btn btn-primary"
                disabled={!read || !signedBy.trim() || action.busy || (substantial && !file && !registerAuthority)}
                onClick={() =>
                  action.run(() =>
                    hub.acceptAgreement(app.id, {
                      version: a.version,
                      signedBy: signedBy.trim(),
                      qualifiedSignatureFile: file || undefined,
                      registerAuthority: registerAuthority || undefined,
                    }),
                  )
                }
              >
                {action.busy ? "Saving…" : "Accept the agreement"}
              </button>
            </div>
          </div>
        )}
      </QueryView>
    </Card>
  );
}

export function SetupPanel({ app }: { app: Application }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const operators = useQuery((h) => h.listOperators(), []);
  const providers = (operators.data ?? []).filter((o) => o.role === "hostingProvider");
  const own = app.setup?.mode === "own" ? app.setup : undefined;
  const [mode, setMode] = useState<"own" | "hosted">(app.setup?.mode ?? "own");
  const [did, setDid] = useState(own?.did ?? "");
  const [dsp, setDsp] = useState(own?.dspEndpoint ?? "");
  const [credentialService, setCredentialService] = useState(own?.credentialService ?? "");
  const [providerId, setProviderId] = useState("");
  const [hostingAgreement, setHostingAgreement] = useState(false);
  const methods = profile.didMethods.map((m) => `did:${m}`).join(", ");

  return (
    <Card title="Set up your connector and wallet" tone="info">
      <p>
        The application has been approved. Set up a connector and a wallet, or engage a hosting provider to operate them for you, and prove control of
        your DID.
      </p>
      <div className="ptf-radio-group">
        <Radio
          name="setupMode"
          checked={mode === "own"}
          onChange={() => setMode("own")}
          label="Own connector and wallet"
          hint="You operate an EDC-compatible connector and an Identity Hub, and keep your keys in a key store that does not release them."
        />
        <Radio
          name="setupMode"
          checked={mode === "hosted"}
          onChange={() => setMode("hosted")}
          disabled={providers.length === 0}
          label="Hosting provider"
          hint="An appointed hosting provider operates the connector, wallet and keys on your behalf; you remain the party to your agreements."
        />
      </div>

      {mode === "own" ? (
        <div className="ptf-form">
          <div className="ptf-form-grid">
            <Field label="DID" hint={`Permitted methods: ${methods}. Hosted under a domain you control.`}>
              <input value={did} onChange={(e) => setDid(e.target.value)} placeholder="did:web:connector.example.org" />
            </Field>
            <Field label="Connector DSP endpoint">
              <input value={dsp} onChange={(e) => setDsp(e.target.value)} placeholder="https://connector.example.org/api/dsp" />
            </Field>
            <Field label="Credential service (Identity Hub) URL" hint="Listed in the DID document as the CredentialService endpoint.">
              <input value={credentialService} onChange={(e) => setCredentialService(e.target.value)} placeholder="https://identity.example.org/api/credentials/v1/participants/..." />
            </Field>
          </div>
          <ErrorText error={action.error} />
          <div>
            <button
              className="btn btn-primary"
              disabled={action.busy || !did.trim() || !dsp.trim() || !credentialService.trim()}
              onClick={() => action.run(() => hub.saveSetup(app.id, { mode: "own", did: did.trim(), dspEndpoint: dsp.trim(), credentialService: credentialService.trim() }))}
            >
              {own ? "Update the endpoints" : "Save and continue"}
            </button>
          </div>
        </div>
      ) : (
        <div className="ptf-form">
          <Field label="Hosting provider" hint="Only providers appointed by the governing authority are listed.">
            <select value={providerId} onChange={(e) => setProviderId(e.target.value)}>
              <option value="">Select…</option>
              {providers.map((p) => (
                <option key={p.participantId} value={p.participantId}>
                  {p.operator}
                </option>
              ))}
            </select>
          </Field>
          <label className="ptf-check">
            <input type="checkbox" checked={hostingAgreement} onChange={(e) => setHostingAgreement(e.target.checked)} />
            <span>
              I accept the hosting agreement. The provider keeps a separate key and credential store for us, signs only on our instruction and hands over the
              configuration if we change provider.
            </span>
          </label>
          <ErrorText error={action.error} />
          <div>
            <button
              className="btn btn-primary"
              disabled={action.busy || !providerId || !hostingAgreement}
              onClick={() => action.run(() => hub.saveSetup(app.id, { mode: "hosted", hostingProviderId: providerId, acceptHostingAgreement: true }))}
            >
              Engage the hosting provider
            </button>
          </div>
        </div>
      )}
    </Card>
  );
}

function fakeJws(challenge: DidChallenge): string {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `${b64({ alg: "EdDSA", kid: `${challenge.did}#key-1`, typ: "JWT" })}.${b64({ iss: challenge.did, aud: challenge.audience, nonce: challenge.challenge })}.c2lnbmF0dXJlLW9mLXRoZS1tb2NrLWtleQ`;
}

export function DidProofPanel({ app }: { app: Application }) {
  const hub = useHub();
  const mock = useMock();
  const action = useAction();
  const [challenge, setChallenge] = useState<DidChallenge | null>(null);
  const [jws, setJws] = useState("");
  if (app.setup?.mode !== "own") return null;

  return (
    <Card title="Prove control of your DID">
      <p>
        Sign the challenge with a key listed in your DID document, as a compact JWS whose payload carries the challenge as <Mono>nonce</Mono> and the hub
        as <Mono>aud</Mono>. This completes the fourth admission check.
      </p>
      {!challenge ? (
        <button className="btn btn-secondary" disabled={action.busy} onClick={() => action.run(async () => setChallenge(await hub.createDidChallenge(app.id)))}>
          Request a challenge
        </button>
      ) : (
        <div className="ptf-stack">
          <pre className="ptf-code">{JSON.stringify({ iss: challenge.did, aud: challenge.audience, nonce: challenge.challenge, exp: challenge.expiresAt }, null, 2)}</pre>
          <p className="ptf-muted">The challenge expires at {formatDateTime(challenge.expiresAt)}.</p>
          <Field label="Signed challenge (JWS)">
            <textarea rows={4} value={jws} onChange={(e) => setJws(e.target.value)} placeholder="eyJhbGciOi..." />
          </Field>
          <div className="ptf-actions">
            {mock && (
              <button className="btn btn-secondary" onClick={() => setJws(fakeJws(challenge))}>
                Sign with a mock key
              </button>
            )}
            <button className="btn btn-primary" disabled={action.busy || !jws.trim()} onClick={() => action.run(() => hub.submitDidProof(app.id, { jws: jws.trim() }))}>
              Submit the proof
            </button>
          </div>
        </div>
      )}
      <ErrorText error={action.error} />
    </Card>
  );
}

export function ConformancePanel({ app }: { app: Application }) {
  const hub = useHub();
  const action = useAction();
  const result = app.conformance;
  const [outcome, setOutcome] = useState<ConformanceResult | undefined>();
  const runTest = () => {
    setOutcome(undefined);
    action.run(async () => setOutcome((await hub.runApplicationConformanceTest(app.id)).conformance));
  };

  return (
    <Card title="Run the onboarding conformance test" tone={result && !result.passed ? "danger" : "info"}>
      <p>
        Your MembershipCredential has been issued into your wallet. The conformance test verifies that your DID resolves, that your wallet presents the
        credential and that your connector answers an authenticated catalogue request and rejects an unauthenticated one.
      </p>
      {result && <ConformanceChecks result={result} />}
      <ErrorText error={action.error} />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={action.busy} onClick={runTest}>
          {action.busy ? "Testing…" : result ? "Run the test again" : "Run the test"}
        </button>
        {outcome && <ConformanceOutcome result={outcome} />}
      </div>
    </Card>
  );
}
