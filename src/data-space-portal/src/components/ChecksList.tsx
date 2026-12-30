import type { ReactNode } from "react";
import type { AdmissionCheck, Application } from "../api/types";
import { CheckBadge } from "./badges";
import { ASSURANCE_EVIDENCE, CHECK_LABELS, EVIDENCE_LABELS, formatDateTime } from "./format";

/** The four admission checks of 3.2 with their evidence; `actions` renders controls per check. */
export function ChecksList({ app, actions }: { app: Application; actions?: (check: AdmissionCheck) => ReactNode }) {
  return (
    <div className="ptf-checks">
      <p className="ptf-muted">
        Required assurance level: <strong>{app.requiredAssurance}</strong>. {ASSURANCE_EVIDENCE[app.requiredAssurance]}
      </p>
      {app.checks.map((check) => (
        <div key={check.id} className="ptf-check-item">
          <div className="ptf-check-head">
            <div>
              <div className="ptf-check-title">{CHECK_LABELS[check.id].title}</div>
              <div className="ptf-check-required">
                Evidence: {CHECK_LABELS[check.id].evidence}
                {check.confirmedBy === "community" && ". Confirmed by the community"}
                {check.repeatedByIssuer && ", repeated by the issuer"}
              </div>
            </div>
            <CheckBadge status={check.status} />
          </div>
          {check.substantialEvidence && <p className="ptf-muted">Verified for substantial assurance: {EVIDENCE_LABELS[check.substantialEvidence]}.</p>}
          {check.evidence.length > 0 && (
            <ul className="ptf-evidence">
              {check.evidence.map((e, i) => (
                <li key={i}>
                  <span>{EVIDENCE_LABELS[e.kind]}:</span> {e.summary} <span>({formatDateTime(e.recordedAt)})</span>
                </li>
              ))}
            </ul>
          )}
          {check.note && <p className="ptf-muted" style={{ marginTop: 6 }}>Note: {check.note}</p>}
          {check.checkedBy && check.checkedAt && (
            <p className="ptf-muted" style={{ marginTop: 4 }}>
              Recorded by {check.checkedBy}, {formatDateTime(check.checkedAt)}
            </p>
          )}
          {actions && actions(check)}
        </div>
      ))}
    </div>
  );
}
