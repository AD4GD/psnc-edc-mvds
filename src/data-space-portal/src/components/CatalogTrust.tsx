import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../api/apiClient";
import { messageOf } from "./HolderCredentials";

/** Whom the catalog trusts, against the Data space page: the admin sees what differs and applies it. */
export function CatalogTrust() {
  const api = useApi();
  const [differences, setDifferences] = useState<string[] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (call: () => Promise<string[]>, done = "") => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setDifferences(await call());
      setNotice(done);
    } catch (err) {
      setError(messageOf(err, "The request failed"));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    run(api.getCatalogTrustDifferences);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="card" style={{ marginBottom: "1rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
        <div>
          <h3>Trusted issuers</h3>
          <p className="text-muted" style={{ margin: "0.25rem 0 0", fontSize: "13px", maxWidth: "70ch" }}>
            {differences?.length === 0
              ? <>The catalog trusts the issuers of the <Link to="/admin/dataspace">Data space</Link> page.</>
              : <>The catalog accepts only credentials of the issuers it trusts. The list comes from the <Link to="/admin/dataspace">Data space</Link> page.</>}
          </p>
        </div>
        <button type="button" className="btn btn-primary" disabled={busy || !differences?.length}
          onClick={() => run(api.applyCatalogTrust, "Applied. The catalog uses it at once.")}>
          Apply to the catalog
        </button>
      </div>
      {!!differences?.length && (
        <div style={{ marginTop: "1rem" }}>
          <strong>Applying will change</strong>
          <ul style={{ margin: "0.25rem 0 0", paddingLeft: "1.25rem", overflowWrap: "anywhere" }}>
            {differences.map((d) => <li key={d}>{d}</li>)}
          </ul>
        </div>
      )}
      <div role="status">{notice && <div className="success-banner" style={{ marginTop: "1rem" }}>{notice}</div>}</div>
      <div role="alert">{error && <div className="error-banner" style={{ marginTop: "1rem" }}>{error}</div>}</div>
    </div>
  );
}
