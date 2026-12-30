import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { AdmissionCheck, AdmissionCheckId, Application, Evidence, RegistryLookupResult, SubstantialEvidence } from "../../api/types";
import { ApplicantCard, DecisionCard, SetupCard } from "../../components/ApplicationSummary";
import { ChecksList } from "../../components/ChecksList";
import { CHECK_LABELS, countryName, formatDateTime } from "../../components/format";
import { OnboardingTimeline } from "../../components/OnboardingTimeline";
import { SignedCopyButton } from "../../components/SignedCopyButton";
import { Card, ErrorText, Field, KeyValues, Modal, Notice, PageHeader, QueryView, Radio } from "../../components/ui";

function actionable(app: Application, check: AdmissionCheck): boolean {
  if (check.id === "didControl") return false;
  if (!["verification", "decision"].includes(app.stage)) return false;
  return app.source.kind === "portal" || Boolean(check.repeatedByIssuer);
}

const SUBSTANTIAL_STATEMENTS: Partial<Record<AdmissionCheckId, { evidence: SubstantialEvidence; text: string }>> = {
  authorisation: { evidence: "registerAuthority", text: "The register lists the person who signed the agreement as a representative of the applicant." },
  agreement: { evidence: "qualifiedSignature", text: "The signed copy carries a valid qualified electronic signature of the person who signed the agreement." },
};

function RecordDialog({ app, check, onClose }: { app: Application; check: AdmissionCheck; onClose: () => void }) {
  const hub = useHub();
  const action = useAction();
  const lookup = useAction();
  const [status, setStatus] = useState<"passed" | "failed">("passed");
  const [note, setNote] = useState("");
  const [evidenceText, setEvidenceText] = useState("");
  const [registry, setRegistry] = useState<RegistryLookupResult | null>(null);
  const [substantial, setSubstantial] = useState(Boolean(check.substantialEvidence));
  const signedCopy = app.agreement?.qualifiedSignatureFile;
  const statement = SUBSTANTIAL_STATEMENTS[check.id];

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

  const record = () =>
    hub.recordCheck(app.id, check.id, {
      status,
      note: note.trim() || undefined,
      evidence: collectEvidence(),
      substantialEvidence: status === "passed" && substantial ? statement?.evidence : undefined,
    });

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
              if (await action.run(() => record())) onClose();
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
      {check.id === "agreement" && (
        <KeyValues
          rows={[
            ["Signed by", app.agreement?.signedBy ?? "—"],
            ["Signed copy", signedCopy ? <SignedCopyButton key="copy" applicationId={app.id} fileName={signedCopy} /> : "Not uploaded"],
          ]}
        />
      )}
      <div className="ptf-radio-group">
        <Radio name="checkResult" checked={status === "passed"} onChange={() => setStatus("passed")} label="Passed" hint="The evidence confirms the check." />
        <Radio name="checkResult" checked={status === "failed"} onChange={() => setStatus("failed")} label="Failed" hint="The evidence does not confirm the check." />
      </div>
      {statement && status === "passed" && app.requiredAssurance === "substantial" && (
        <>
          <p className="ptf-muted">
            The application requires substantial assurance. It can be approved once one of two statements is recorded: a valid qualified signature on the agreement,
            or the signatory's authority in the register.
          </p>
          <label className="ptf-check">
            <input
              type="checkbox"
              checked={substantial}
              disabled={check.id === "agreement" && app.source.kind === "portal" && !signedCopy}
              onChange={(e) => setSubstantial(e.target.checked)}
            />
            <span>{statement.text}</span>
          </label>
        </>
      )}
      <Field label={status === "failed" ? "Why the check failed" : "Note"} required={status === "failed"}>
        <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <Field label="Evidence" hint="Recorded with the check and kept for the duration of the membership and the retention period.">
        <input value={evidenceText} onChange={(e) => setEvidenceText(e.target.value)} />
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
                The MembershipCredential is being delivered to the wallet. <Link to="/issuer/issuance">Issuance</Link>
              </Notice>
            )}
            <div className="ptf-stack">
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
              <Card title="Onboarding">
                <OnboardingTimeline app={a} />
              </Card>
              <DecisionCard app={a} />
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
