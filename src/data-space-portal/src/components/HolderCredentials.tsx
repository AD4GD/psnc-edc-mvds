import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ConnectorCredentialsState, CredentialOrder, CredentialRow } from "../api/apiClient";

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

export const STATE_BADGE: Record<CredentialRow["state"], string> = {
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

export const messageOf = (err: unknown, fallback: string) => (err instanceof Error && err.message ? err.message : fallback);

export const needsAttention = (row: CredentialRow) => row.state !== "valid";

/** Where a holder's credentials are read, ordered and deleted. */
export interface CredentialsSource {
  state: () => Promise<ConnectorCredentialsState>;
  order: (types: string[]) => Promise<CredentialOrder[]>;
  orderStatus: (orders: CredentialOrder[]) => Promise<CredentialOrder[]>;
  remove: (resourceId: string) => Promise<void>;
}

/** The credentials in a holder's Identity Hub, with ordering that follows the issuers' answers. */
export function useHolderCredentials(source: CredentialsSource) {
  const [state, setState] = useState<ConnectorCredentialsState | null>(null);
  const [stateError, setStateError] = useState("");
  const [loading, setLoading] = useState(false);
  const [ordering, setOrdering] = useState(false);
  const [orderError, setOrderError] = useState("");
  const [results, setResults] = useState<Record<string, Result>>({});
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const loadState = async () => {
    setLoading(true);
    setStateError("");
    try {
      setState(await source.state());
    } catch (err) {
      setState(null);
      setStateError(messageOf(err, "Failed to read the Identity Hub"));
    } finally {
      setLoading(false);
    }
  };

  const waitForIssuer = async (orders: CredentialOrder[]) => {
    const waiting = new Map(orders.filter((o) => o.outcome === "requested").map((o) => [o.type, o]));
    const deadline = Date.now() + WAIT_MS;
    while (waiting.size > 0 && Date.now() < deadline && mounted.current) {
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
      if (!mounted.current) return;
      let outcomes: CredentialOrder[];
      try {
        outcomes = await source.orderStatus([...waiting.values()]);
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
    setResults((prev) => ({
      ...prev,
      ...Object.fromEntries(types.map((t) => [t, { type: t, outcome: "requested", waiting: true } as Result])),
    }));
    try {
      const orders = await source.order(types);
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

  return { state, stateError, loading, loadState, order, ordering, orderError, results, remove: source.remove };
}

/** Table of the credentials with their older versions and deletion, and the outcome of the last order. */
export function HolderCredentials({ credentials, holder, actions }: {
  credentials: ReturnType<typeof useHolderCredentials>;
  holder: string;
  actions: ReactNode;
}) {
  const { state, stateError, loading, loadState, order, ordering, orderError, results, remove } = credentials;
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [toDelete, setToDelete] = useState<{ row: CredentialRow; inUse: boolean } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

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
      await remove(toDelete.row.resource_id);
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

  return (
    <>
      {stateError && <div className="error-banner">{stateError}</div>}

      {state && (
        <div className="card" style={{ marginTop: "1.5rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <h3 style={{ margin: 0 }}>Credentials in the Identity Hub</h3>
            <div style={{ display: "flex", gap: "8px" }}>
              <button className="btn btn-secondary btn-with-icon" onClick={loadState} disabled={loading}><RefreshIcon spinning={loading} />{loading ? "Refreshing..." : "Refresh"}</button>
              {actions}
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
              <div className="error-banner">This is the credential in use: without it the {holder} has none of this type until a new one is issued.</div>
            )}
            <p className="text-muted" style={{ fontSize: "13px" }}>It is removed from the Identity Hub only; the issuer's revocation list is not changed.</p>
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={deleteCredential} disabled={deleting}>{deleting ? "Deleting..." : "Delete"}</button>
              <button className="btn btn-secondary" onClick={() => setToDelete(null)} disabled={deleting}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
