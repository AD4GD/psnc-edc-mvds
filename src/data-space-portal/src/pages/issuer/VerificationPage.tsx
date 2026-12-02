import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { AdmissionCheck, Application, Evidence, RegistryLookupResult } from "../../api/types";
import { ApplicantCard, DecisionCard, SetupCard } from "../../components/ApplicationSummary";
import { ChecksList } from "../../components/ChecksList";
import { CHECK_LABELS, countryName, formatDateTime } from "../../components/format";
import { OnboardingTimeline } from "../../components/OnboardingTimeline";
import { Card, ErrorText, Field, KeyValues, Modal, Notice, PageHeader, QueryView, Radio } from "../../components/ui";

function actionable(app: Application, check: AdmissionCheck): boolean {
  if (check.id === "didControl") return false;
  if (!["verification", "decision"].includes(app.stage)) return false;
  return app.source.kind === "portal" || Boolean(check.repeatedByIssuer);
}

function RecordDialog({ app, check, onClose }: { app: Application; check: AdmissionCheck; onClose: () => void }) {
  const hub = useHub();
  const action = useAction();
  const lookup = useAction();
  const [status, setStatus] = useState<"passed" | "failed">("passed");
  const [note, setNote] = useState("");
  const [evidenceText, setEvidenceText] = useState("");
  const [registry, setRegistry] = useState<RegistryLookupResult | null>(null);

  const collectEvidence = (): Evidence[] => {
    const kind: Evidence["kind"] = check.id === "existence" ? "registerEntry" : check.id === "authorisation" ? "emailDomain" : "signedAgreement";
    const evidence: Evidence[] = [];
    if (registry) {
      evidence.push({
        kind: "registerEntry",
        summary: registry.found ? `Found in ${registry.register} as "${registry.registeredName}", status ${registry.status}.` : `No entry in ${registry.register}.`,
        recordedAt: registry.checkedAt,
      });
    }
    if (evidenceText.trim()) evidence.push({ kind, summary: evidenceText.trim(), recordedAt: new Date().toISOString() });
    return evidence;
  };

  return (
    <Modal
      title={CHECK_LABELS[check.id].title}
      onClose={onClose}
      wide
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            className={`btn ${status === "passed" ? "btn-approve" : "btn-reject"}`}
            disabled={action.busy || (status === "failed" && !note.trim())}
            onClick={async () => {
              if (await action.run(() => hub.recordCheck(app.id, check.id, { status, note: note.trim() || undefined, evidence: collectEvidence() }))) onClose();
            }}
          >
            Record: {status}
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">Required evidence: {CHECK_LABELS[check.id].evidence}.</p>
      {check.id === "existence" && (
        <Card title="Register lookup">
          <KeyValues
            rows={[
              ["Identifier", `${app.applicant.legalIdentifier.type.toUpperCase()} ${app.applicant.legalIdentifier.value}`],
              ["Country", countryName(app.applicant.country)],
            ]}
          />
          <div style={{ marginTop: 10 }}>
            <button
              className="btn btn-secondary btn-sm"
              disabled={lookup.busy}
              onClick={() => lookup.run(async () => setRegistry(await hub.lookupRegistry({ identifier: app.applicant.legalIdentifier, country: app.applicant.country })))}
            >
              Look up in the register
            </button>
          </div>
          <ErrorText error={lookup.error} />
          {registry && (
            <>
              <Notice tone={registry.found ? "success" : "danger"} title={registry.found ? "Entry found" : "No entry found"} />
              <KeyValues
                rows={[
                  ["Register", registry.register],
                  ["Checked", formatDateTime(registry.checkedAt)],
                  ...(registry.found
                    ? ([
                        ["Registered name", registry.registeredName ?? "—"],
                        ["Status", registry.status ?? "—"],
                        ["Representatives", registry.representatives?.join(", ") ?? "—"],
                      ] as [string, string][])
                    : []),
                ]}
              />
            </>
          )}
        </Card>
      )}
      {check.id === "authorisation" && (
        <>
          <KeyValues
            rows={[
              ["Contact person", app.applicant.contact.name],
              ["Contact email", app.applicant.contact.email],
              ["Website", app.applicant.website ?? "—"],
            ]}
          />
          <p className="ptf-muted">Compare the email domain with the applicant's domain.</p>
        </>
      )}
      {check.id === "agreement" && app.requiredAssurance === "substantial" && (
        <p className="ptf-muted">Substantial assurance: verify the qualified electronic signature on the uploaded agreement, or the representative's authority in the register.</p>
      )}
      <div className="ptf-radio-group">
        <Radio name="checkResult" checked={status === "passed"} onChange={() => setStatus("passed")} label="Passed" hint="The evidence confirms the check." />
        <Radio name="checkResult" checked={status === "failed"} onChange={() => setStatus("failed")} label="Failed" hint="The evidence does not confirm the check." />
      </div>
      <Field label="Evidence (optional)" hint="Recorded with the check and kept for the duration of the membership and the retention period.">
        <input value={evidenceText} onChange={(e) => setEvidenceText(e.target.value)} />
      </Field>
      <Field label={status === "failed" ? "Why the check failed" : "Note (optional)"}>
        <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <ErrorText error={action.error} />
    </Modal>
  );
}

export function VerificationPage() {
  const { applicationId = "" } = useParams();
  const app = useQuery((hub) => hub.getApplication(applicationId), [applicationId]);
  const [recording, setRecording] = useState<AdmissionCheck | null>(null);

  return (
    <div className="page ptf-wide">
      <QueryView query={app}>
        {(a) => (
          <>
            <PageHeader title={a.applicant.legalName} subtitle={`Application ${a.reference}`} back={{ to: "/issuer/verification", label: "Verification" }} />
            {a.source.kind === "community" && (
              <Notice>
                Submitted by {a.source.communityName}, which confirmed the admission checks. The issuer relies on the confirmation and repeats only the checks the
                profile specifies.
              </Notice>
            )}
            {a.stage === "issuance" && (
              <Notice tone="success">
                Ready for issuance. <Link to="/issuer/issuance">Open the issuance queue</Link>
              </Notice>
            )}
            <div className="ptf-grid-2">
              <Card title="Admission checks">
                <ChecksList
                  app={a}
                  actions={(check) =>
                    actionable(a, check) && (
                      <div style={{ marginTop: 10 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => setRecording(check)}>
                          {check.status === "pending" ? "Record the result" : "Change the result"}
                        </button>
                      </div>
                    )
                  }
                />
              </Card>
              <div className="ptf-stack">
                <Card title="Onboarding">
                  <OnboardingTimeline app={a} />
                </Card>
                <DecisionCard app={a} />
              </div>
            </div>
            <div style={{ marginTop: 16 }}>
              <ApplicantCard app={a} />
              <SetupCard app={a} />
            </div>
            {recording && <RecordDialog app={a} check={recording} onClose={() => setRecording(null)} />}
          </>
        )}
      </QueryView>
    </div>
  );
}
