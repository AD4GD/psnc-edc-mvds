import { useState } from "react";
import { useAction, useHub } from "../../api/apiContext";
import type { ConformanceResult, Participant } from "../../api/types";
import { ConformanceChecks, ConformanceOutcome } from "../../components/Conformance";
import { FIELD_INFO } from "../../components/format";
import { Card, Empty, ErrorText, Field, KeyValues, Mono, Notice, PageHeader, QueryView, SuccessMark } from "../../components/ui";
import { useOwnParticipant } from "./useOwnParticipant";

function EndpointsForm({ p }: { p: Participant }) {
  const hub = useHub();
  const action = useAction();
  const [dsp, setDsp] = useState(p.connector?.dspEndpoint ?? "");
  const [cs, setCs] = useState(p.connector?.credentialService ?? "");
  const [saved, setSaved] = useState(false);
  const edit = (setter: (value: string) => void) => (e: { target: { value: string } }) => {
    setSaved(false);
    setter(e.target.value);
  };
  const changed = dsp.trim() !== (p.connector?.dspEndpoint ?? "") || cs.trim() !== (p.connector?.credentialService ?? "");

  return (
    <Card title="Endpoints">
      <p>The DSP endpoint is listed in the participant directory. Keep the DID document, connector and wallet reachable.</p>
      <div className="ptf-form-grid">
        <Field label="Connector DSP endpoint" required info={FIELD_INFO.dspEndpoint}>
          <input value={dsp} onChange={edit(setDsp)} />
        </Field>
        <Field label="Credential service URL" required info={FIELD_INFO.credentialService}>
          <input value={cs} onChange={edit(setCs)} />
        </Field>
      </div>
      <ErrorText error={action.error} />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button
          className="btn btn-primary"
          disabled={!changed || action.busy}
          onClick={async () => setSaved(await action.run(() => hub.updateConnector(p.id, { dspEndpoint: dsp.trim(), credentialService: cs.trim() })))}
        >
          Save the endpoints
        </button>
        {saved && <SuccessMark>Endpoints saved</SuccessMark>}
      </div>
    </Card>
  );
}

export function ConnectorPage() {
  const { participant } = useOwnParticipant();
  const hub = useHub();
  const test = useAction();
  const [outcome, setOutcome] = useState<ConformanceResult | null>(null);
  const runTest = (participantId: string) => {
    setOutcome(null);
    test.run(async () => setOutcome(await hub.runConformanceTest(participantId)));
  };

  return (
    <div className="page ptf-wide">
      <PageHeader title="Connector" subtitle="Your DID, connector and wallet, operated by you or by a hosting provider." />
      <QueryView query={participant}>
        {(p) => (
          <>
            <div className="ptf-stack">
              <Card title="Identity">
                <KeyValues
                  rows={[
                    ["DID", <Mono key="d">{p.did}</Mono>],
                    ["Operated by", p.hosting ? `${p.hosting.providerName} (hosting provider)` : "The participant"],
                    ["DSP endpoint", p.connector ? <Mono key="e">{p.connector.dspEndpoint}</Mono> : "—"],
                    ["Credential service", p.connector ? <Mono key="c">{p.connector.credentialService}</Mono> : "—"],
                  ]}
                />
                {p.hosting && (
                  <p className="ptf-muted" style={{ marginTop: 12 }}>
                    The hosting provider keeps a separate key and credential store for you and signs only on your instruction. You may change provider at any
                    time; you then receive new credentials for your new DID.
                  </p>
                )}
              </Card>
              {p.hosting ? (
                <Card title="Endpoints">
                  <Notice>Your hosting provider manages the endpoints.</Notice>
                </Card>
              ) : (
                <EndpointsForm p={p} />
              )}
            </div>
            <Card
              title="Conformance test"
              className="ptf-spaced"
              tone={p.lastConformance && !p.lastConformance.passed ? "danger" : undefined}
            >
              <p className="ptf-muted">
                The issuer repeats the test before each renewal of your credentials, and it is repeated after each major change. The governing authority may
                test you at any time.
              </p>
              {p.lastConformance ? <ConformanceChecks result={p.lastConformance} /> : <Empty>The test has not been run.</Empty>}
              <ErrorText error={test.error} />
              <div className="ptf-actions" style={{ marginTop: 12 }}>
                <button className="btn btn-primary" disabled={test.busy} onClick={() => runTest(p.id)}>
                  {test.busy ? "Testing…" : p.lastConformance ? "Run the test again" : "Run the test"}
                </button>
                {outcome && <ConformanceOutcome result={outcome} />}
              </div>
            </Card>
          </>
        )}
      </QueryView>
    </div>
  );
}
