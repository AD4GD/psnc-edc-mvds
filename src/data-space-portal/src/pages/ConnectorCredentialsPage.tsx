import { useState, useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import {
  useApi,
  type Connector,
  type CredentialRow,
  type DataspaceCredential,
  type IssuedVc,
} from "../api/apiClient";
import { HolderCredentials, STATE_BADGE, messageOf, needsAttention, useHolderCredentials } from "../components/HolderCredentials";

function EyeIcon({ off }: { off: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" />
      <circle cx="12" cy="12" r="3" />
      {off && <path d="M3 3l18 18" />}
    </svg>
  );
}

const regionNames = new Intl.DisplayNames(["en"], { type: "region" });
const regionLabel = (code: string) => `${regionNames.of(code)} (${code})`;
// https://w3id.org/dpv#ScientificResearch -> Scientific research
const purposeLabel = (iri: string) => {
  const words = iri.slice(iri.indexOf("#") + 1).replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

export function ConnectorCredentialsPage() {
  const { connectorId = "" } = useParams();
  const api = useApi();
  const [connector, setConnector] = useState<Connector | null | undefined>(undefined);
  // The key stays in this tab's memory: it is sent with each call and never stored.
  const [access, setAccess] = useState({ url: "", key: "" });
  const [picking, setPicking] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [claims, setClaims] = useState({ region: "", purpose: "" });
  const [catalogue, setCatalogue] = useState<DataspaceCredential[]>([]);
  const [catalogueError, setCatalogueError] = useState("");
  // Without access to the Identity Hub: the hub only issues, the user stores the result.
  const [manual, setManual] = useState(false);
  const [issued, setIssued] = useState<IssuedVc[]>([]);
  const [copied, setCopied] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const [issueError, setIssueError] = useState("");
  const [showKey, setShowKey] = useState(false);

  useEffect(() => {
    api.listMyConnectors().then(
      (list) => {
        const found = list.find((c) => c.id === connectorId) ?? null;
        setConnector(found);
        setAccess((p) => ({ ...p, url: found?.identity_hub_url ?? "" }));
      },
      () => setConnector(null)
    );
  }, [connectorId]);

  useEffect(() => {
    api.getDataspaceCredentials().then(
      (list) => {
        const participant = list.filter((c) => c.holder === "participant");
        const declared = participant.map((c) => c.claims).find((c) => c.region && c.purpose);
        setCatalogue(participant);
        setClaims({ region: declared?.region?.[0] ?? "", purpose: declared?.purpose?.[0] ?? "" });
      },
      (err) => setCatalogueError(messageOf(err, "Failed to load the credentials of the data space"))
    );
  }, []);

  const credentialInfo = (type: string) => catalogue.find((c) => c.type === type);
  const declaredClaims = (types: Iterable<string>) => [...types].map((t) => credentialInfo(t)?.claims).find((c) => c?.region && c?.purpose);

  const hubAccess = connector?.is_virtual ? {} : { identity_hub_identity_url: access.url, identity_hub_api_key: access.key };
  const canAccess = !!connector && (connector.is_virtual || (!!access.url && !!access.key));
  const credentials = useHolderCredentials({
    state: () => api.getConnectorCredentials(connectorId, hubAccess),
    order: (types) => api.orderConnectorCredentials(connectorId, hubAccess, types, declaredClaims(types) ? claims : undefined),
    orderStatus: (orders) => api.getOrderStatus(connectorId, hubAccess, orders),
    remove: (resourceId) => api.deleteConnectorCredential(connectorId, hubAccess, resourceId),
  });
  const { state, loading, loadState } = credentials;
  const busy = issuing || credentials.ordering;

  // A managed connector needs no key, so its state is shown at once.
  useEffect(() => {
    if (connector?.is_virtual) loadState();
  }, [connector]);

  const openPicker = () => {
    setSelected(new Set((state?.credentials ?? []).filter(needsAttention).map((r) => r.type)));
    setIssueError("");
    setManual(false);
    setPicking(true);
  };

  const openManualPicker = () => {
    setSelected(new Set(catalogue.filter((c) => c.issued_by === "hub").map((c) => c.type)));
    setIssueError("");
    setManual(true);
    setPicking(true);
  };

  const toggle = (type: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(type)) next.add(type);
      return next;
    });

  const pickerRows: { type: string; state?: CredentialRow["state"] }[] = manual
    ? catalogue.filter((c) => c.issued_by === "hub")
    : state?.credentials ?? [];
  const allTypes = pickerRows.map((r) => r.type);
  const claimOptions = declaredClaims(selected);
  const allSelected = allTypes.length > 0 && allTypes.every((t) => selected.has(t));
  const replacing = manual ? [] : (state?.credentials ?? []).filter((r) => r.state === "valid" && selected.has(r.type));

  const issueForManualStorage = async (types: string[]) => {
    setIssuing(true);
    setIssueError("");
    setPicking(false);
    try {
      setIssued(await api.requestVc(connectorId, types, declaredClaims(types) ? claims : undefined));
    } catch (err) {
      setIssueError(messageOf(err, "Could not issue the credentials"));
    } finally {
      setIssuing(false);
    }
  };

  const copyCurl = async (vc: IssuedVc) => {
    const url = (access.url || "<IDENTITY_HUB_URL>").replace(/\/$/, "");
    const context = vc.credential_metadata?.participant_context_id ?? "<PARTICIPANT_CONTEXT_ID>";
    await navigator.clipboard.writeText(`curl -X POST "${url}/v1alpha/participants/${context}/credentials" \\
  -H "x-api-key: <API_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '${(vc.credential_metadata?.raw_vc ?? "{}").replace(/'/g, "'\\''")}'`);
    setCopied(vc.id);
  };

  const submit = () => {
    const types = allTypes.filter((t) => selected.has(t));
    if (types.length === 0) return;
    if (manual) {
      issueForManualStorage(types);
      return;
    }
    if (replacing.length > 0 && !confirming) {
      setConfirming(true);
      return;
    }
    setPicking(false);
    setConfirming(false);
    credentials.order(types);
  };

  if (connector === undefined) return <div className="page"><p>Loading...</p></div>;
  if (connector === null) {
    return (
      <div className="page">
        <p>Connector not found.</p>
        <Link to="/connectors" className="btn btn-secondary">Back to connectors</Link>
      </div>
    );
  }

  return (
    <div className="page page-wide">
      <p><Link to="/connectors">← Connectors</Link></p>
      <h1>{connector.name}</h1>
      <p className="subtitle"><code>{connector.did}</code></p>

      {!connector.is_virtual && (
        <div className="card">
          <h3>Identity Hub access</h3>
          <p className="text-muted" style={{ fontSize: "13px" }}>
            The API key is sent with each request to your Identity Hub and is never stored; it stays in this tab until you leave the page.
          </p>
          <div className="form-grid">
            <div className="form-field">
              <label>Identity Hub URL</label>
              <input type="url" value={access.url} placeholder="https://your-ih/api/identity"
                onChange={(e) => setAccess((p) => ({ ...p, url: e.target.value }))} />
            </div>
            <div className="form-field">
              <label>API Key</label>
              <div className="input-with-action">
                <input type={showKey ? "text" : "password"} autoComplete="off" value={access.key} placeholder="super-user API key"
                  onChange={(e) => setAccess((p) => ({ ...p, key: e.target.value }))} />
                <button type="button" className={`input-action${showKey ? " active" : ""}`} title={showKey ? "Hide" : "Show"} aria-label={showKey ? "Hide API key" : "Show API key"}
                  onClick={() => setShowKey((v) => !v)}>
                  <EyeIcon off={showKey} />
                </button>
              </div>
            </div>
          </div>
          {!state && (
            <button className="btn btn-primary" onClick={loadState} disabled={loading || !canAccess}>
              {loading ? "Checking..." : "Check credentials"}
            </button>
          )}
          <p className="text-muted" style={{ fontSize: "13px", marginTop: "12px" }}>
            Prefer not to give the key?{" "}
            <button type="button" className="btn btn-secondary btn-sm" onClick={openManualPicker} disabled={busy || catalogue.length === 0}>
              Get curl commands instead
            </button>
          </p>
        </div>
      )}

      {catalogueError && <div className="error-banner">{catalogueError}</div>}
      {issueError && <div className="error-banner">{issueError}</div>}

      <HolderCredentials credentials={credentials} holder="connector"
        actions={<button className="btn btn-primary" onClick={openPicker} disabled={busy}>Request</button>} />

      {issued.length > 0 && (
        <div className="card" style={{ marginTop: "1.5rem" }}>
          <h3>Issued credentials</h3>
          <p className="text-muted" style={{ fontSize: "13px" }}>
            They are not in your Identity Hub yet. Copy each command, put your Identity Hub key in place of API_KEY and run it. Then delete older
            credentials of the same type from your Identity Hub: policies read the claims of all of them.
          </p>
          {issued.map((vc) => (
            <div key={vc.id} style={{ display: "flex", gap: "12px", alignItems: "center", margin: "10px 0" }}>
              <strong>{vc.credential_type}</strong>
              <button className="btn btn-secondary btn-sm" onClick={() => copyCurl(vc)}>{copied === vc.id ? "✓ Copied" : "Copy curl"}</button>
            </div>
          ))}
        </div>
      )}

      {picking && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Request credentials</h3>
            <label style={{ display: "flex", gap: "8px", margin: "8px 0" }}>
              <input type="checkbox" checked={allSelected}
                onChange={() => setSelected(allSelected ? new Set() : new Set(allTypes))} />
              <strong>Select all</strong>
            </label>
            {pickerRows.map((row) => (
              <label key={row.type} style={{ display: "flex", gap: "8px", margin: "8px 0", alignItems: "center" }}>
                <input type="checkbox" checked={selected.has(row.type)} onChange={() => toggle(row.type)} />
                <span>{row.type}</span>
                {row.state && <span className={`badge ${STATE_BADGE[row.state]}`}>{row.state.replace("_", " ")}</span>}
              </label>
            ))}
            {claimOptions && (
              <div className="form-grid" style={{ marginLeft: "24px" }}>
                <div className="form-field">
                  <label>Region</label>
                  <select value={claims.region} onChange={(e) => setClaims((p) => ({ ...p, region: e.target.value }))}>
                    {claimOptions.region?.map((r) => <option key={r} value={r}>{regionLabel(r)}</option>)}
                  </select>
                </div>
                <div className="form-field">
                  <label>Purpose</label>
                  <select value={claims.purpose} onChange={(e) => setClaims((p) => ({ ...p, purpose: e.target.value }))}>
                    {claimOptions.purpose?.map((p) => <option key={p} value={p}>{purposeLabel(p)}</option>)}
                  </select>
                </div>
              </div>
            )}
            {confirming && (
              <div className="error-banner" style={{ marginTop: "12px" }}>
                This replaces the current {replacing.map((r) => r.type).join(", ")}: once the new credential is issued, the old one is no longer used.
              </div>
            )}
            <div className="modal-actions">
              <button className="btn btn-primary" onClick={submit} disabled={selected.size === 0}>
                {confirming ? "Replace and request" : "Request"}
              </button>
              <button className="btn btn-secondary" onClick={() => { setPicking(false); setConfirming(false); }}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
