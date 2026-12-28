import { useState, useEffect, useCallback, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import {
  useApi,
  type Connector,
  type ConnectorCredentialsState,
  type CredentialOrder,
  type CredentialRow,
  type DataspaceCredential,
  type IssuedVc,
} from "../api/apiClient";

const POLL_MS = 3000;
const WAIT_MS = 30000;

function TrashIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M6 6l1 14a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-14M10 11v6M14 11v6" />
    </svg>
  );
}

function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg className={spinning ? "spin" : undefined} width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12a9 9 0 1 1-2.64-6.36M21 4v5h-5" />
    </svg>
  );
}

function EyeIcon({ off }: { off: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" />
      <circle cx="12" cy="12" r="3" />
      {off && <path d="M3 3l18 18" />}
    </svg>
  );
}

function EllipsisCell({ value }: { value: string }) {
  const textRef = useRef<HTMLSpanElement>(null);
  const [show, setShow] = useState(false);
  const enter = () => setShow(!!textRef.current && textRef.current.scrollWidth > textRef.current.clientWidth);
  return (
    <td className="ellipsis-cell" onMouseEnter={enter} onMouseLeave={() => setShow(false)}>
      <code ref={textRef} className="ellipsis-text" style={{ fontSize: "0.8em" }}>{value}</code>
      <div className={`ellipsis-popup${show ? " show" : ""}`}><code>{value}</code></div>
    </td>
  );
}

const STATE_BADGE: Record<CredentialRow["state"], string> = {
  valid: "badge-approved",
  missing: "badge-requested",
  expired: "badge-requested",
  revoked: "badge-rejected",
  suspended: "badge-rejected",
  not_stored: "badge-rejected",
};

type Result = CredentialOrder & { waiting?: boolean; timedOut?: boolean };

function formatDate(iso?: string): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
}

function formatDateTime(iso?: string): string {
  if (!iso) return "-";
  const d = new Date(iso);
  const time = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return `${formatDate(iso)} ${time}`;
}

function describeError(error: unknown): string {
  return typeof error === "string" ? error : JSON.stringify(error);
}

const messageOf = (err: unknown, fallback: string) => (err instanceof Error && err.message ? err.message : fallback);

const regionNames = new Intl.DisplayNames(["en"], { type: "region" });
const regionLabel = (code: string) => `${regionNames.of(code)} (${code})`;
// https://w3id.org/dpv#ScientificResearch -> Scientific research
const purposeLabel = (iri: string) => {
  const words = iri.slice(iri.indexOf("#") + 1).replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
};

const needsAttention = (row: CredentialRow) => row.state !== "valid";

export function ConnectorCredentialsPage() {
  const { connectorId = "" } = useParams();
  const api = useApi();
  const [connector, setConnector] = useState<Connector | null | undefined>(undefined);
  // The key stays in this tab's memory: it is sent with each call and never stored.
  const [access, setAccess] = useState({ url: "", key: "" });
  const [state, setState] = useState<ConnectorCredentialsState | null>(null);
  const [stateError, setStateError] = useState("");
  const [loading, setLoading] = useState(false);
  const [picking, setPicking] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [claims, setClaims] = useState({ region: "", purpose: "" });
  const [catalogue, setCatalogue] = useState<DataspaceCredential[]>([]);
  // Without access to the Identity Hub: the hub only issues, the user stores the result.
  const [manual, setManual] = useState(false);
  const [issued, setIssued] = useState<IssuedVc[]>([]);
  const [copied, setCopied] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [ordering, setOrdering] = useState(false);
  const [orderError, setOrderError] = useState("");
  const [results, setResults] = useState<Record<string, Result>>({});
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [showKey, setShowKey] = useState(false);
  const [toDelete, setToDelete] = useState<{ row: CredentialRow; inUse: boolean } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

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
      (err) => setStateError(messageOf(err, "Failed to load the credentials of the data space"))
    );
  }, []);

  const credentialInfo = (type: string) => catalogue.find((c) => c.type === type);
  const declaredClaims = (types: Iterable<string>) => [...types].map((t) => credentialInfo(t)?.claims).find((c) => c?.region && c?.purpose);

  const hubAccess = useCallback(
    () => (connector?.is_virtual ? {} : { identity_hub_identity_url: access.url, identity_hub_api_key: access.key }),
    [connector, access]
  );
  const canAccess = !!connector && (connector.is_virtual || (!!access.url && !!access.key));

  const loadState = useCallback(async () => {
    setLoading(true);
    setStateError("");
    try {
      setState(await api.getConnectorCredentials(connectorId, hubAccess()));
    } catch (err) {
      setState(null);
      setStateError(messageOf(err, "Failed to read the Identity Hub"));
    } finally {
      setLoading(false);
    }
  }, [connectorId, hubAccess]);

  // A managed connector needs no key, so its state is shown at once.
  useEffect(() => {
    if (connector?.is_virtual) loadState();
  }, [connector]);

  const toggleExpanded = (type: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (!next.delete(type)) next.add(type);
      return next;
    });

  const deleteCredential = async () => {
    if (!toDelete?.row.resource_id) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await api.deleteConnectorCredential(connectorId, hubAccess(), toDelete.row.resource_id);
      setToDelete(null);
      await loadState();
    } catch (err) {
      setToDelete(null);
      setDeleteError(messageOf(err, "Could not delete the credential"));
    } finally {
      setDeleting(false);
    }
  };

  const deleteCell = (row: CredentialRow, inUse: boolean) =>
    row.resource_id ? (
      <button className="icon-btn" title="Delete" aria-label={`Delete ${row.type}`} onClick={() => setToDelete({ row, inUse })} disabled={deleting}>
        <TrashIcon />
      </button>
    ) : null;

  const openPicker = () => {
    setSelected(new Set((state?.credentials ?? []).filter(needsAttention).map((r) => r.type)));
    setOrderError("");
    setManual(false);
    setPicking(true);
  };

  const openManualPicker = () => {
    setSelected(new Set(catalogue.filter((c) => c.issued_by === "hub").map((c) => c.type)));
    setOrderError("");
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

  const waitForIssuer = async (orders: CredentialOrder[]) => {
    const waiting = new Map(orders.filter((o) => o.outcome === "requested").map((o) => [o.type, o]));
    const deadline = Date.now() + WAIT_MS;
    while (waiting.size > 0 && Date.now() < deadline && mounted.current) {
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
      if (!mounted.current) return;
      let outcomes: CredentialOrder[];
      try {
        outcomes = await api.getOrderStatus(connectorId, hubAccess(), [...waiting.values()]);
      } catch (err) {
        setOrderError(messageOf(err, "Could not read the outcome of the order"));
        break;
      }
      const settled = outcomes.filter((o) => o.outcome !== "pending");
      settled.forEach((o) => waiting.delete(o.type));
      setResults((prev) => ({ ...prev, ...Object.fromEntries(settled.map((o) => [o.type, o])) }));
    }
    setResults((prev) => ({
      ...prev,
      ...Object.fromEntries([...waiting.keys()].map((t) => [t, { ...prev[t], waiting: false, timedOut: true }])),
    }));
  };

  const order = async (types: string[]) => {
    setOrdering(true);
    setOrderError("");
    setPicking(false);
    setConfirming(false);
    setResults((prev) => ({
      ...prev,
      ...Object.fromEntries(types.map((t) => [t, { type: t, outcome: "requested", waiting: true } as Result])),
    }));
    try {
      const orders = await api.orderConnectorCredentials(
        connectorId,
        hubAccess(),
        types,
        declaredClaims(types) ? claims : undefined
      );
      setResults((prev) => ({
        ...prev,
        ...Object.fromEntries(orders.map((o) => [o.type, { ...o, waiting: o.outcome === "requested" }])),
      }));
      await waitForIssuer(orders);
      if (mounted.current) await loadState();
    } catch (err) {
      setOrderError(messageOf(err, "Order failed"));
      setResults({});
    } finally {
      setOrdering(false);
    }
  };

  const issueForManualStorage = async (types: string[]) => {
    setOrdering(true);
    setOrderError("");
    setPicking(false);
    try {
      setIssued(await api.requestVc(connectorId, types, declaredClaims(types) ? claims : undefined));
    } catch (err) {
      setOrderError(messageOf(err, "Could not issue the credentials"));
    } finally {
      setOrdering(false);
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
    order(types);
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
            <button type="button" className="btn btn-secondary btn-sm" onClick={openManualPicker} disabled={ordering || catalogue.length === 0}>
              Get curl commands instead
            </button>
          </p>
        </div>
      )}

      {stateError && <div className="error-banner">{stateError}</div>}

      {state && (
        <div className="card" style={{ marginTop: "1.5rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <h3 style={{ margin: 0 }}>Credentials in the Identity Hub</h3>
            <div style={{ display: "flex", gap: "8px" }}>
              <button className="btn btn-secondary btn-with-icon" onClick={loadState} disabled={loading}><RefreshIcon spinning={loading} />{loading ? "Refreshing..." : "Refresh"}</button>
              <button className="btn btn-primary" onClick={openPicker} disabled={ordering}>Request</button>
            </div>
          </div>
          <div className="table-wrapper" style={{ marginTop: "12px" }}>
          <table className="data-table fixed" style={{ minWidth: "960px" }}>
            <colgroup>
              <col style={{ width: "27%" }} /><col /><col style={{ width: "165px" }} /><col style={{ width: "125px" }} /><col style={{ width: "120px" }} /><col style={{ width: "62px" }} />
            </colgroup>
            <thead>
              <tr><th>Type</th><th>Issuer</th><th>Issued</th><th>Valid until</th><th>State</th><th></th></tr>
            </thead>
            <tbody>
              {state.credentials.map((row) => {
                const older = row.older ?? [];
                const open = expanded.has(row.type);
                return [
                  <tr key={row.type}>
                    <td>
                      {older.length > 0 ? (
                        <button style={{ background: "none", border: "none", padding: 0, color: "inherit", font: "inherit", cursor: "pointer", textAlign: "left" }} onClick={() => toggleExpanded(row.type)} aria-expanded={open}>
                          {open ? "▾" : "▸"} {row.type} <span className="text-muted">(+{older.length} older)</span>
                        </button>
                      ) : (
                        row.type
                      )}
                    </td>
                    {row.issuer ? <EllipsisCell value={row.issuer} /> : <td>-</td>}
                    <td className="nowrap">{formatDateTime(row.issued_at)}</td>
                    <td className="nowrap">{formatDate(row.expires_at)}</td>
                    <td>
                      <span className={`badge ${STATE_BADGE[row.state]}`}>{row.state.replace("_", " ")}</span>
                      {row.revocation_checked === false && (
                        <span className="text-muted" style={{ fontSize: "12px", marginLeft: "6px" }}>revocation not checked</span>
                      )}
                    </td>
                    <td>{deleteCell(row, true)}</td>
                  </tr>,
                  ...(open
                    ? older.map((o) => (
                        <tr key={o.resource_id ?? o.credential_id} style={{ opacity: 0.85 }}>
                          <td style={{ paddingLeft: "24px" }}>↳ older</td>
                          {o.issuer ? <EllipsisCell value={o.issuer} /> : <td>-</td>}
                          <td className="nowrap">{formatDateTime(o.issued_at)}</td>
                          <td className="nowrap">{formatDate(o.expires_at)}</td>
                          <td><span className={`badge ${STATE_BADGE[o.state]}`}>{o.state.replace("_", " ")}</span></td>
                          <td>{deleteCell(o, false)}</td>
                        </tr>
                      ))
                    : []),
                ];
              })}
            </tbody>
          </table>
          </div>
        </div>
      )}

      {orderError && <div className="error-banner">{orderError}</div>}
      {deleteError && <div className="error-banner">{deleteError}</div>}

      {Object.keys(results).length > 0 && (
        <div className="card" style={{ marginTop: "1.5rem" }}>
          <h3>Request result</h3>
          {Object.values(results).map((r) => (
            <div key={r.type} style={{ margin: "10px 0" }}>
              <strong>{r.type}</strong>{" "}
              {r.outcome === "issued" && <span className="badge badge-approved">issued</span>}
              {r.outcome === "rejected" && <span className="badge badge-rejected">rejected</span>}
              {r.outcome === "failed" && <span className="badge badge-rejected">failed</span>}
              {r.waiting && <span className="text-muted">waiting for the issuer...</span>}
              {r.timedOut && <span className="badge badge-requested">still waiting</span>}
              {r.outcome === "rejected" && (
                <div className="text-muted" style={{ fontSize: "13px" }}>
                  {r.reason ?? "The issuer gave no reason."}
                  {r.also_known_as_missing && (
                    <div>
                      Give this DID to the administrator of the satellite to add to your party's alsoKnownAs:{" "}
                      <code>{r.holder_did}</code>
                    </div>
                  )}
                </div>
              )}
              {r.outcome === "failed" && <div className="text-muted" style={{ fontSize: "13px" }}>{describeError(r.error)}</div>}
              {(r.outcome === "rejected" || r.outcome === "failed" || r.timedOut) && (
                <button className="btn btn-secondary btn-sm" style={{ marginLeft: "8px" }} onClick={() => order([r.type])} disabled={ordering}>
                  Retry
                </button>
              )}
            </div>
          ))}
        </div>
      )}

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

      {toDelete && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Delete credential</h3>
            <p><strong>{toDelete.row.type}</strong></p>
            <p className="text-muted" style={{ fontSize: "13px" }}>
              Issued {formatDateTime(toDelete.row.issued_at)}, valid until {formatDate(toDelete.row.expires_at)},{" "}
              <span className={`badge ${STATE_BADGE[toDelete.row.state]}`}>{toDelete.row.state.replace("_", " ")}</span>
            </p>
            {toDelete.inUse && (
              <div className="error-banner">This is the credential in use: without it the connector has none of this type until a new one is issued.</div>
            )}
            <p className="text-muted" style={{ fontSize: "13px" }}>It is removed from the Identity Hub only; the issuer's revocation list is not changed.</p>
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={deleteCredential} disabled={deleting}>{deleting ? "Deleting..." : "Delete"}</button>
              <button className="btn btn-secondary" onClick={() => setToDelete(null)} disabled={deleting}>Cancel</button>
            </div>
          </div>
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
