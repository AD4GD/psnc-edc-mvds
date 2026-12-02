import { useState } from "react";
import { useAction, useHub } from "../../api/apiContext";
import type { Participant } from "../../api/types";
import { CONFORMANCE_LABELS, formatDateTime } from "../../components/format";
import { Card, ErrorText, Field, KeyValues, Mono, Notice, PageHeader, QueryView } from "../../components/ui";
import { useOwnParticipant } from "./useOwnParticipant";

function EndpointsForm({ p }: { p: Participant }) {
  const hub = useHub();
  const action = useAction();
  const [dsp, setDsp] = useState(p.connector?.dspEndpoint ?? "");
  const [cs, setCs] = useState(p.connector?.credentialService ?? "");

  return (
    <Card title="Endpoints">
      <p>The DSP endpoint is listed in the participant directory. Keep the DID document, connector and wallet reachable.</p>
      <div className="ptf-form-grid">
        <Field label="Connector DSP endpoint">
          <input value={dsp} onChange={(e) => setDsp(e.target.value)} />
        </Field>
        <Field label="Credential service URL">
          <input value={cs} onChange={(e) => setCs(e.target.value)} />
        </Field>
      </div>
      <ErrorText error={action.error} />
      <div style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={action.busy} onClick={() => action.run(() => hub.updateConnector(p.id, { dspEndpoint: dsp.trim(), credentialService: cs.trim() }))}>
          Save the endpoints
        </button>
      </div>
    </Card>
  );
}

export function ConnectorPage() {
  const { participant } = useOwnParticipant();
  const hub = useHub();
  const test = useAction();

  return (
    <div className="page ptf-wide">
      <PageHeader title="Connector" subtitle="Your DID, connector and wallet, operated by you or by a hosting provider." section="9.1, 9.5, 11.1" />
      <QueryView query={participant}>
        {(p) => (
          <>
            <div className="ptf-grid-2">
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
            <Card title="Conformance test" className="ptf-spaced" tone={p.lastConformance && !p.lastConformance.passed ? "danger" : undefined}>
              <p>The test is repeated at each credential renewal and after each major change; the governing authority may test you at any time.</p>
              {p.lastConformance ? (
                <KeyValues
                  rows={[
                    ["Last run", `${formatDateTime(p.lastConformance.ranAt)} · ${p.lastConformance.passed ? "passed" : "failed"}`],
                    ...p.lastConformance.checks.map(
                      (c) => [CONFORMANCE_LABELS[c.id], `${c.passed ? "✓" : "✕"} ${c.detail}`] as [string, string],
                    ),
                  ]}
                />
              ) : (
                <p>The test has not been run.</p>
              )}
              <ErrorText error={test.error} />
              <div style={{ marginTop: 12 }}>
                <button className="btn btn-secondary" disabled={test.busy} onClick={() => test.run(() => hub.runConformanceTest(p.id))}>
                  {test.busy ? "Testing…" : "Run the test"}
                </button>
              </div>
            </Card>
          </>
        )}
      </QueryView>
    </div>
  );
}
