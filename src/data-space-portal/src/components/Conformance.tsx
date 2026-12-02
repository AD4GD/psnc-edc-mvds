import type { ConformanceResult } from "../api/types";
import { CONFORMANCE_LABELS, formatDateTime } from "./format";
import { Badge, Icon } from "./ui";

export function ConformanceStatus({ result }: { result?: ConformanceResult }) {
  if (!result) return <span className="ptf-muted">Not run</span>;
  return (
    <span className="ptf-conformance-status">
      <Badge tone={result.passed ? "success" : "danger"}>{result.passed ? "Passed" : "Failed"}</Badge>
      <span>{formatDateTime(result.ranAt)}</span>
    </span>
  );
}

export function ConformanceChecks({ result }: { result: ConformanceResult }) {
  const passed = result.checks.filter((c) => c.passed).length;
  return (
    <div className="ptf-conformance">
      <div className="ptf-conformance-summary">
        <ConformanceStatus result={result} />
        <span className="ptf-muted">
          {passed} of {result.checks.length} checks passed
        </span>
      </div>
      <ul className="ptf-results">
        {result.checks.map((c) => (
          <li key={c.id} className={c.passed ? "passed" : "failed"}>
            <span className="ptf-result-marker">
              <Icon name={c.passed ? "check" : "close"} />
            </span>
            <span className="ptf-result-name">{CONFORMANCE_LABELS[c.id]}</span>
            <span className="ptf-result-detail">{c.detail}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
