import { useState, useEffect, useCallback, useMemo } from "react";
import { Link } from "react-router-dom";
import { useApi, type Connector, type IssuedVc } from "../api/apiClient";
import { ihStateLabel, type IhCredentialResource } from "../api/identityHubClient";
import { DataTable } from "../components/DataTable";
import { useAuth } from "../auth/AuthContext";

function formatDate(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
}

const REGIONS = ["eu", "us", "apac"];
const PURPOSES = ["research", "commercial", "education"];

export function RequestVcPage() {
  const { user } = useAuth();
  const ishare = user?.onboarding_mode === "ishare";
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [connectorsLoading, setConnectorsLoading] = useState(true);
  const [selectedConnectorId, setSelectedConnectorId] = useState("");
  const [issueStatus, setIssueStatus] = useState<"idle" | "submitting" | "success" | "error">("idle");
  const [message, setMessage] = useState("");
  const [includeMembership, setIncludeMembership] = useState(true);
  const [includeDataProcessor, setIncludeDataProcessor] = useState(true);
  const [dpClaims, setDpClaims] = useState({ region: "eu", purpose: "research" });
  const [issuedVcs, setIssuedVcs] = useState<IssuedVc[]>([]);
  const [vcsLoading, setVcsLoading] = useState(true);
  const [vcsError, setVcsError] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const [pushingVc, setPushingVc] = useState<IssuedVc | null>(null);
  const [pushForm, setPushForm] = useState({ identity_hub_identity_url: "", identity_hub_api_key: "" });
  const [pushStatus, setPushStatus] = useState<"idle" | "submitting">("idle");
  const [pushError, setPushError] = useState("");
  // Session-only record of VCs pushed via this button - the hub can't know whether
  // a credential was pushed out-of-band, so this only reflects pushes made here.
  const [pushedIds, setPushedIds] = useState<Set<string>>(new Set());
  // Identity Hub inspection - on-demand only; the API key is forwarded for the
  // single request and never stored (in the browser or the backend).
  const [ihForm, setIhForm] = useState({ url: "", apiKey: "" });
  const [ihCreds, setIhCreds] = useState<IhCredentialResource[] | null>(null);
  const [ihStatus, setIhStatus] = useState<"idle" | "loading">("idle");
  const [ihError, setIhError] = useState("");
  const [ihCheckedAt, setIhCheckedAt] = useState<Date | null>(null);
  const api = useApi();

  const fetchConnectors = useCallback(async () => {
    try {
      setConnectorsLoading(true);
      const data = await api.listMyConnectors();
      setConnectors(data);
      setSelectedConnectorId((prev) => prev || data[0]?.id || "");
    } catch {
      setConnectors([]);
    } finally {
      setConnectorsLoading(false);
    }
  }, []);

  const fetchVcs = useCallback(async () => {
    try {
      setVcsLoading(true);
      const data = await api.getMyVcs();
      setIssuedVcs([...data].sort((a, b) =>
        new Date(b.issued_at ?? 0).getTime() - new Date(a.issued_at ?? 0).getTime()
      ));
      setVcsError("");
    } catch (err: any) {
      setVcsError(err.message || "Failed to load issued VCs");
    } finally {
      setVcsLoading(false);
    }
  }, []);

  useEffect(() => { fetchConnectors(); fetchVcs(); }, [fetchConnectors, fetchVcs]);

  // Prefill the Identity Hub URL from the selected connector; clear stale
  // results when switching connectors (they belong to another participant context).
  useEffect(() => {
    const connector = connectors.find((c) => c.id === selectedConnectorId);
    setIhForm((p) => ({ ...p, url: connector?.identity_hub_url || p.url }));
    setIhCreds(null);
    setIhError("");
    setIhCheckedAt(null);
  }, [selectedConnectorId, connectors]);

  const selectedConnector = useMemo(
    () => connectors.find((c) => c.id === selectedConnectorId),
    [connectors, selectedConnectorId]
  );

  const connectorForVc = useCallback(
    (vc: IssuedVc): Connector | undefined =>
      connectors.find((c) => c.id === vc.credential_metadata?.connector_id || c.did === vc.credential_metadata?.connector_did),
    [connectors]
  );

  const issuedTypesForSelectedConnector = useMemo(() => {
    const types = new Set<string>();
    if (!selectedConnector) return types;
    for (const vc of issuedVcs) {
      if (
        vc.credential_type &&
        vc.credential_metadata?.connector_did === selectedConnector.did &&
        connectorForVc(vc)?.id === selectedConnectorId
      ) {
        types.add(vc.credential_type);
      }
    }
    return types;
  }, [issuedVcs, selectedConnectorId, selectedConnector, connectorForVc]);

  const hasIssuedMembership = issuedTypesForSelectedConnector.has("MembershipCredential");
  const hasIssuedDataProcessor = issuedTypesForSelectedConnector.has("DataProcessorCredential");

  const handleIssue = async () => {
    if (!selectedConnectorId) return;
    const credentialTypes = [
      ...(includeMembership ? ["MembershipCredential"] : []),
      ...(includeDataProcessor ? ["DataProcessorCredential"] : []),
    ];
    if (credentialTypes.length === 0) return;
    setIssueStatus("submitting");
    setMessage("");
    try {
      const result = await api.requestVc(
        selectedConnectorId,
        credentialTypes,
        includeDataProcessor ? dpClaims : undefined
      );
      setIssueStatus("success");
      setMessage(result.message || "VCs issued successfully!");
      await fetchVcs();
    } catch (err: any) {
      setIssueStatus("error");
      setMessage(err.message || "VC request failed");
    }
  };

  const openPush = (vc: IssuedVc) => {
    const connector = connectorForVc(vc);
    setPushingVc(vc);
    setPushForm({
      identity_hub_identity_url: vc.credential_storage_ref || connector?.identity_hub_url || "",
      identity_hub_api_key: "",
    });
    setPushError("");
  };

  const handlePush = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pushingVc) return;
    setPushStatus("submitting");
    setPushError("");
    try {
      await api.pushVc(pushingVc.id, pushForm);
      setPushedIds((prev) => new Set(prev).add(pushingVc.id));
      setPushingVc(null);
    } catch (err: any) {
      setPushError(err.message || "Push to Identity Hub failed");
    } finally {
      setPushStatus("idle");
    }
  };

  const handleCheckIh = async () => {
    if (!selectedConnector || !ihForm.url || !ihForm.apiKey) return;
    setIhStatus("loading");
    setIhError("");
    try {
      const creds = await api.listIhCredentials({
        connector_id: selectedConnector.id,
        identity_hub_identity_url: ihForm.url,
        identity_hub_api_key: ihForm.apiKey,
      });
      setIhCreds(creds as IhCredentialResource[]);
      setIhCheckedAt(new Date());
    } catch (err: any) {
      setIhError(err.message || "Failed to fetch credentials from the Identity Hub");
      setIhCreds(null);
      setIhCheckedAt(null);
    } finally {
      setIhStatus("idle");
    }
  };

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(id);
      setTimeout(() => setCopied(null), 2000);
    });
  };

  const buildCurl = (vc: IssuedVc): string => {
    const connector = connectorForVc(vc);
    const ihUrl = vc.credential_storage_ref || connector?.identity_hub_url || "<IDENTITY_HUB_URL>";
    const participantContextId = vc.credential_metadata?.participant_context_id ?? "<PARTICIPANT_CONTEXT_ID>";
    const rawVc = vc.credential_metadata?.raw_vc ?? "{}";
    return `curl -X POST "${ihUrl.replace(/\/$/, "")}/v1alpha/participants/${participantContextId}/credentials" \\
  -H "x-api-key: <API_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '${rawVc}'`;
  };

  const vcColumns = [
    {
      header: "Issued",
      render: (vc: IssuedVc) => vc.issued_at ? formatDate(vc.issued_at) : "-",
    },
    {
      header: "Type",
      render: (vc: IssuedVc) => vc.credential_type ?? "-",
    },
    {
      header: "Connector",
      render: (vc: IssuedVc) => (
        <div>
          {vc.credential_metadata?.connector_name && <div>{vc.credential_metadata.connector_name}</div>}
          <code style={{ fontSize: "0.8em", wordBreak: "break-all" }}>
            {vc.credential_metadata?.connector_did ?? "-"}
          </code>
        </div>
      ),
    },
    {
      header: "Status",
      render: (vc: IssuedVc) => (
        <span className={`badge ${vc.status === "active" ? "badge-onboarded" : "badge-rejected"}`}>
          {vc.status}
        </span>
      ),
    },
    {
      header: "Actions",
      stopPropagation: true,
      render: (vc: IssuedVc) => (
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          <button className="btn btn-primary btn-sm" onClick={() => openPush(vc)}>
            {pushedIds.has(vc.id) ? "✓ Pushed - push again" : "Push to Identity Hub"}
          </button>
          {vc.credential_metadata?.raw_vc && (
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => copyToClipboard(vc.credential_metadata!.raw_vc!, `vc-${vc.id}`)}
            >
              {copied === `vc-${vc.id}` ? "✓ Copied" : "Copy VC"}
            </button>
          )}
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => copyToClipboard(buildCurl(vc), `curl-${vc.id}`)}
          >
            {copied === `curl-${vc.id}` ? "✓ Copied" : "Copy curl"}
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="page">
      <h1>Verifiable Credentials</h1>
      <p className="subtitle">
        Issue verifiable credentials for your registered connectors. Issued VCs can be pushed to
        your Identity Hub or handled manually.
      </p>

      {connectorsLoading ? (
        <p>Loading...</p>
      ) : connectors.length === 0 ? (
        <div className="card">
          <h3>🔌 Register a connector first</h3>
          <p className="text-muted" style={{ marginBottom: "12px" }}>
            Credentials are issued for a registered connector (its DID and participant context ID).
            You haven't registered any connectors yet.
          </p>
          <Link to="/connectors" className="btn btn-primary">Go to Connectors</Link>
        </div>
      ) : (
        <div className="card">
          <h3>🎫 Issue credentials</h3>
          <p className="text-muted" style={{ fontSize: "13px", margin: "0 0 4px" }}>
            Select the connector to issue credentials for.
          </p>
          <div className="connector-picker">
            {connectors.map((c) => (
              <button
                type="button"
                key={c.id}
                className={`connector-option${selectedConnectorId === c.id ? " selected" : ""}`}
                onClick={() => setSelectedConnectorId(c.id)}
              >
                <div className="connector-name">
                  🔌 {c.name}
                  {!ishare && c.visible_in_catalog && <span className="badge badge-onboarded">in catalog</span>}
                </div>
                <div className="connector-meta"><code>{c.did}</code></div>
                <div className="connector-meta">Context ID: {c.participant_context_id}</div>
              </button>
            ))}
          </div>
          <p className="text-muted" style={{ fontSize: "13px", margin: "8px 0 4px" }}>
            Credentials to issue:
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: "10px", margin: "0 0 16px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={includeMembership}
                onChange={(e) => setIncludeMembership(e.target.checked)}
              />
              <span>MembershipCredential</span>
              {hasIssuedMembership && <span className="badge badge-onboarded">already issued</span>}
              <span className="text-muted" style={{ fontSize: "12px" }}>
                Built from your organization profile
              </span>
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={includeDataProcessor}
                onChange={(e) => setIncludeDataProcessor(e.target.checked)}
              />
              <span>DataProcessorCredential</span>
              {hasIssuedDataProcessor && <span className="badge badge-onboarded">already issued</span>}
              <span className="text-muted" style={{ fontSize: "12px" }}>
                Declares how you process data (used by access policies)
              </span>
            </label>
            {includeDataProcessor && (
              <div className="form-grid" style={{ marginLeft: "24px" }}>
                <div className="form-field">
                  <label>Region</label>
                  <select
                    value={dpClaims.region}
                    onChange={(e) => setDpClaims((p) => ({ ...p, region: e.target.value }))}
                  >
                    {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </div>
                <div className="form-field">
                  <label>Purpose</label>
                  <select
                    value={dpClaims.purpose}
                    onChange={(e) => setDpClaims((p) => ({ ...p, purpose: e.target.value }))}
                  >
                    {PURPOSES.map((p) => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
              </div>
            )}
          </div>
          {issueStatus === "success" && <div className="success-banner">{message}</div>}
          {issueStatus === "error" && <div className="error-banner">{message}</div>}
          <button
            className="btn btn-primary"
            onClick={handleIssue}
            disabled={
              issueStatus === "submitting" ||
              !selectedConnectorId ||
              (!includeMembership && !includeDataProcessor)
            }
          >
            {issueStatus === "submitting"
              ? "Issuing..."
              : selectedConnector
                ? `Issue VCs for ${selectedConnector.name}`
                : "Issue VCs"}
          </button>
        </div>
      )}

      {connectors.length > 0 && (
        <div className="card" style={{ marginTop: "2.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
            <h3 style={{ margin: 0 }}>🛡️ Credentials in your Identity Hub</h3>
            <span className="badge badge-participant">API key never stored</span>
          </div>
          <p className="text-muted" style={{ fontSize: "13px", margin: "8px 0 12px" }}>
            Inspect what is currently stored in the Identity Hub of{" "}
            <strong>{selectedConnector?.name ?? "the selected connector"}</strong>. The API key is
            used <strong>only to forward this single request</strong> to the Identity Hub - it is
            never stored or logged anywhere.
          </p>
          <div className="form-grid">
            <div className="form-field">
              <label>Identity Hub URL</label>
              <input
                type="url"
                value={ihForm.url}
                onChange={(e) => setIhForm((p) => ({ ...p, url: e.target.value }))}
                placeholder="https://your-ih/api/identity"
              />
            </div>
            <div className="form-field">
              <label>API Key</label>
              <input
                type="password"
                autoComplete="off"
                value={ihForm.apiKey}
                onChange={(e) => setIhForm((p) => ({ ...p, apiKey: e.target.value }))}
                placeholder="super-user API key"
              />
            </div>
          </div>
          {ihError && <div className="error-banner">{ihError}</div>}
          <div style={{ display: "flex", alignItems: "center", gap: "12px", marginTop: "8px" }}>
            <button
              className="btn btn-primary"
              onClick={handleCheckIh}
              disabled={ihStatus === "loading" || !selectedConnector || !ihForm.url || !ihForm.apiKey}
            >
              {ihStatus === "loading"
                ? "Checking..."
                : ihCreds
                  ? "🔄 Refresh credentials"
                  : "🔍 Check credentials"}
            </button>
            {ihCheckedAt && (
              <span className="text-muted" style={{ fontSize: "12px" }}>
                Checked at {ihCheckedAt.toLocaleTimeString()} · {ihCreds?.length ?? 0} credential
                {(ihCreds?.length ?? 0) === 1 ? "" : "s"}
              </span>
            )}
          </div>
          {ihCreds && ihCreds.length === 0 && (
            <p className="text-muted" style={{ marginTop: "12px" }}>
              No credentials are stored in this Identity Hub yet.
            </p>
          )}
          {ihCreds && ihCreds.length > 0 && (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))",
                gap: "12px",
                marginTop: "16px",
              }}
            >
              {ihCreds.map((res, i) => {
                const cred = res.verifiableCredential?.credential;
                const types = (cred?.type ?? []).filter((t) => t !== "VerifiableCredential");
                const issuer = typeof cred?.issuer === "string" ? cred.issuer : cred?.issuer?.id;
                const state = ihStateLabel(res.state);
                return (
                  <div
                    key={res.id ?? i}
                    className="card"
                    style={{ margin: 0, borderLeft: "3px solid #346bea" }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <strong>{types.length > 0 ? types.join(", ") : "VerifiableCredential"}</strong>
                      {state && (
                        <span className={`badge ${state === "ISSUED" ? "badge-approved" : "badge-requested"}`}>
                          {state}
                        </span>
                      )}
                    </div>
                    {issuer && (
                      <div className="text-muted" style={{ fontSize: "12px", marginTop: "6px", wordBreak: "break-all" }}>
                        Issuer: <code>{issuer}</code>
                      </div>
                    )}
                    <div className="text-muted" style={{ fontSize: "12px", marginTop: "4px" }}>
                      {cred?.issuanceDate && <>Issued: {formatDate(cred.issuanceDate)}</>}
                      {cred?.issuanceDate && cred?.expirationDate && " · "}
                      {cred?.expirationDate && <>Expires: {formatDate(cred.expirationDate)}</>}
                    </div>
                    <details style={{ marginTop: "8px" }}>
                      <summary style={{ cursor: "pointer", fontSize: "12px" }} className="text-muted">
                        Raw credential
                      </summary>
                      <pre
                        style={{
                          fontSize: "11px",
                          overflow: "auto",
                          maxHeight: "240px",
                          marginTop: "6px",
                        }}
                      >
                        {JSON.stringify(res, null, 2)}
                      </pre>
                    </details>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      <div style={{ marginTop: "2.5rem" }}>
        <DataTable
          title="Issued VCs"
          columns={vcColumns}
          rows={issuedVcs}
          keyFn={(vc) => vc.id}
          loading={vcsLoading}
          error={vcsError}
          emptyMessage="No VCs have been issued yet."
          onRefresh={fetchVcs}
          pageSize={10}
        />
      </div>

      {pushingVc && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Push VC to Identity Hub</h3>
            <p className="text-muted" style={{ fontSize: "0.85em" }}>
              The API key is used only to forward this single push to the Identity Hub - it is
              never stored or logged anywhere.
            </p>
            <form onSubmit={handlePush} className="form">
              <div className="form-field">
                <label>Identity Hub URL *</label>
                <input
                  required
                  type="url"
                  value={pushForm.identity_hub_identity_url}
                  onChange={(e) => setPushForm((p) => ({ ...p, identity_hub_identity_url: e.target.value }))}
                  placeholder="https://your-ih/api/identity"
                />
              </div>
              <div className="form-field">
                <label>API Key *</label>
                <input
                  required
                  type="password"
                  autoComplete="off"
                  value={pushForm.identity_hub_api_key}
                  onChange={(e) => setPushForm((p) => ({ ...p, identity_hub_api_key: e.target.value }))}
                  placeholder="super-user API key"
                />
              </div>
              {pushError && <div className="error-banner">{pushError}</div>}
              <div className="modal-actions">
                <button type="submit" className="btn btn-primary" disabled={pushStatus === "submitting"}>
                  {pushStatus === "submitting" ? "Pushing..." : "Push"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setPushingVc(null)}
                  disabled={pushStatus === "submitting"}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
