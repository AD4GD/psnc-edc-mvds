import { useState, useEffect, useCallback, useMemo } from "react";
import { Link } from "react-router-dom";
import { useApi, type Connector, type IssuedVc } from "../api/apiClient";
import { DataTable } from "../components/DataTable";

function formatDate(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
}

export function RequestVcPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [connectorsLoading, setConnectorsLoading] = useState(true);
  const [selectedConnectorId, setSelectedConnectorId] = useState("");
  const [issueStatus, setIssueStatus] = useState<"idle" | "submitting" | "success" | "error">("idle");
  const [message, setMessage] = useState("");
  const [issuedVcs, setIssuedVcs] = useState<IssuedVc[]>([]);
  const [vcsLoading, setVcsLoading] = useState(true);
  const [vcsError, setVcsError] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const [pushingVc, setPushingVc] = useState<IssuedVc | null>(null);
  const [pushForm, setPushForm] = useState({ identity_hub_identity_url: "", identity_hub_api_key: "" });
  const [pushStatus, setPushStatus] = useState<"idle" | "submitting">("idle");
  const [pushError, setPushError] = useState("");
  // Session-only record of VCs pushed via this button — the hub can't know whether
  // a credential was pushed out-of-band, so this only reflects pushes made here.
  const [pushedIds, setPushedIds] = useState<Set<string>>(new Set());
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

  const selectedConnector = useMemo(
    () => connectors.find((c) => c.id === selectedConnectorId),
    [connectors, selectedConnectorId]
  );

  const connectorForVc = useCallback(
    (vc: IssuedVc): Connector | undefined =>
      connectors.find((c) => c.id === vc.credential_metadata?.connector_id || c.did === vc.credential_metadata?.connector_did),
    [connectors]
  );

  const handleIssue = async () => {
    if (!selectedConnectorId) return;
    setIssueStatus("submitting");
    setMessage("");
    try {
      const result = await api.requestVc(selectedConnectorId);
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
      render: (vc: IssuedVc) => vc.issued_at ? formatDate(vc.issued_at) : "—",
    },
    {
      header: "Type",
      render: (vc: IssuedVc) => vc.credential_type ?? "—",
    },
    {
      header: "Connector",
      render: (vc: IssuedVc) => (
        <div>
          {vc.credential_metadata?.connector_name && <div>{vc.credential_metadata.connector_name}</div>}
          <code style={{ fontSize: "0.8em", wordBreak: "break-all" }}>
            {vc.credential_metadata?.connector_did ?? "—"}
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
            {pushedIds.has(vc.id) ? "✓ Pushed — push again" : "Push to Identity Hub"}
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
        <p>Loading…</p>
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
                  {c.visible_in_catalog && <span className="badge badge-onboarded">in catalog</span>}
                </div>
                <div className="connector-meta"><code>{c.did}</code></div>
                <div className="connector-meta">Context ID: {c.participant_context_id}</div>
              </button>
            ))}
          </div>
          {issueStatus === "success" && <div className="success-banner">{message}</div>}
          {issueStatus === "error" && <div className="error-banner">{message}</div>}
          <button
            className="btn btn-primary"
            onClick={handleIssue}
            disabled={issueStatus === "submitting" || !selectedConnectorId}
          >
            {issueStatus === "submitting"
              ? "Issuing…"
              : selectedConnector
                ? `Issue VCs for ${selectedConnector.name}`
                : "Issue VCs"}
          </button>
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
        />
      </div>

      {pushingVc && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Push VC to Identity Hub</h3>
            <p className="text-muted" style={{ fontSize: "0.85em" }}>
              The API key is used for this request only and is never stored.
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
                  value={pushForm.identity_hub_api_key}
                  onChange={(e) => setPushForm((p) => ({ ...p, identity_hub_api_key: e.target.value }))}
                  placeholder="super-user API key"
                />
              </div>
              {pushError && <div className="error-banner">{pushError}</div>}
              <div className="modal-actions">
                <button type="submit" className="btn btn-primary" disabled={pushStatus === "submitting"}>
                  {pushStatus === "submitting" ? "Pushing…" : "Push"}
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
