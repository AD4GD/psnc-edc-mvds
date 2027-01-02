import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useApi, type DataspaceCredential, type DataspaceDescription } from "../api/apiClient";

type Row = { key: string; type: string; issuer: string; holders: DataspaceCredential["holders"]; schemaUrl: string };
type Draft = { dataspaceId: string; catalogRole: string; rows: Row[] };

const HOLDERS = [["participant", "Participants"], ["federated-catalog", "Federated Catalog"]] as const;
// Opens every offer to whoever presents it, so the hub refuses it to participants.
const CATALOG_ONLY = "FederatedCatalogCredential";
const DID = "did:[a-z0-9]+:\\S+";
const IRI = "[a-z][a-z0-9+.\\-]*:\\S+";

const emptyRow = (): Row => ({ key: crypto.randomUUID(), type: "", issuer: "", holders: ["participant"], schemaUrl: "" });

const toDraft = (d: DataspaceDescription): Draft => ({
  dataspaceId: d.dataspaceId ?? "",
  catalogRole: d.catalogRole ?? "",
  rows: d.credentials.map((c) => ({ key: crypto.randomUUID(), type: c.type, issuer: c.issuer, holders: c.holders, schemaUrl: c.schemaUrl ?? "" })),
});

const content = (draft: Draft) => JSON.stringify([draft.dataspaceId, draft.catalogRole, draft.rows.map((r) => [r.type, r.issuer, HOLDERS.map(([h]) => r.holders.includes(h)), r.schemaUrl])]);

export function describeError(err: unknown): string {
  const text = err instanceof Error ? err.message : String(err);
  try {
    const body = JSON.parse(text);
    return String(body.message ?? body.detail ?? text).replace("Value error, ", "");
  } catch {
    return text;
  }
}

export function AdminDataspacePage() {
  const api = useApi();
  // Only iSHARE credentials name the data space and the catalog's role; elsewhere the catalog has a credential of its own.
  const ishare = useAuth().user?.onboarding_mode === "ishare";
  const [saved, setSaved] = useState<DataspaceDescription | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [copied, setCopied] = useState(false);

  const show = (description: DataspaceDescription) => {
    setSaved(description);
    setDraft(toDraft(description));
  };

  useEffect(() => {
    api.getDataspace().then(show).catch((err) => setError(describeError(err)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const change = async (call: () => Promise<DataspaceDescription>, done: string) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      show(await call());
      setNotice(done);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
      setResetting(false);
    }
  };

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft) return;
    change(() => api.updateDataspace({
      dataspaceId: (ishare && draft.dataspaceId) || null,
      catalogRole: (ishare && draft.catalogRole) || null,
      credentials: draft.rows.map(({ type, issuer, holders, schemaUrl }) => ({ type, issuer, holders, schemaUrl: schemaUrl || null })),
    }), "Saved. Now apply it on the Federated Catalog page; connectors keep their list until they import this one.");
  };

  const setRow = (key: string, patch: Partial<Row>) =>
    setDraft((d) => d && { ...d, rows: d.rows.map((r) => (r.key === key ? { ...r, ...patch } : r)) });

  const setType = (key: string, type: string) =>
    setRow(key, type === CATALOG_ONLY ? { type, holders: ["federated-catalog"] } : { type });

  const copyAddress = async () => {
    await navigator.clipboard.writeText(api.dataspaceUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (!draft || !saved) {
    return <div className="page">{error ? <div className="error-banner">{error}</div> : <p className="text-muted">Loading...</p>}</div>;
  }

  const hubIssuer = saved.credentials.find((c) => c.issued_by === "hub")?.issuer;
  const issuers = [...new Set(saved.credentials.map((c) => c.issuer))];
  const dirty = content(draft) !== content(toDraft(saved));

  return (
    <div className="page">
      <h1>Data space</h1>
      <p className="subtitle">The credentials its members use and who may issue them.</p>

      <div className="card" style={{ marginBottom: "24px" }}>
        <h3>Address for connectors</h3>
        <p>
          Connectors import the issuers{ishare && ", the data space id and the catalog role"} from this public address.
          A change here reaches them only after they import it again; the catalog gets it when you apply it
          on the <Link to="/admin/federated-catalog">Federated Catalog</Link> page.
        </p>
        <div style={{ display: "flex", gap: "12px", alignItems: "center", flexWrap: "wrap" }}>
          <code style={{ wordBreak: "break-all" }}>{api.dataspaceUrl}</code>
          <button type="button" className="btn btn-secondary btn-sm" onClick={copyAddress}>{copied ? "✓ Copied" : "Copy"}</button>
        </div>
      </div>

      <form className="form" onSubmit={save}>
        {ishare && <fieldset>
          <legend>Names in credentials</legend>
          <div className="form-grid">
            <div className="form-field">
              <label htmlFor="dataspace-id">Data space id</label>
              <span id="dataspace-id-hint" className="form-hint">IRI in the credentials' dataspaces[].id. Optional.</span>
              <input id="dataspace-id" value={draft.dataspaceId} pattern={IRI} title="An IRI, e.g. https://example.org/dataspaces/soil"
                aria-describedby="dataspace-id-hint" autoCapitalize="none" spellCheck={false}
                onChange={(e) => setDraft({ ...draft, dataspaceId: e.target.value.trim() })} />
            </div>
            <div className="form-field">
              <label htmlFor="catalog-role">Catalog role</label>
              <span id="catalog-role-hint" className="form-hint">Who has this role in the data space is its catalog and sees every offer. Optional.</span>
              <input id="catalog-role" value={draft.catalogRole} pattern={IRI} title="An IRI, e.g. https://example.org/roles/FederatedCatalog"
                aria-describedby="catalog-role-hint" autoCapitalize="none" spellCheck={false}
                onChange={(e) => setDraft({ ...draft, catalogRole: e.target.value.trim() })} />
            </div>
          </div>
        </fieldset>}

        <p className="text-muted" style={{ fontSize: "13px", margin: 0 }}>
          A credential is issued only to the holders ticked here. Clearing one stops new credentials; those already issued stay valid until they expire or are revoked.
          The catalog needs every type the connectors ask for, usually the membership and the DataProcessorCredential; without one they refuse to list their offers to it.
        </p>

        <datalist id="issuers">{issuers.map((i) => <option key={i} value={i} />)}</datalist>

        {draft.rows.map((row) => {
          const fromHub = row.issuer === hubIssuer;
          const id = (field: string) => `${field}-${row.key}`;
          return (
            <fieldset key={row.key}>
              <legend style={{ textTransform: "none", letterSpacing: 0 }}>{row.type || "New credential"}</legend>
              <div className="form-grid">
                <div className="form-field">
                  <label htmlFor={id("type")}>Type</label>
                  <input id={id("type")} value={row.type} required pattern="[A-Za-z][A-Za-z0-9]*" title="Letters and digits, e.g. MembershipCredential"
                    autoCapitalize="none" spellCheck={false} onChange={(e) => setType(row.key, e.target.value.trim())} />
                </div>
                <div className="form-field">
                  <span id={id("holders")} className="form-hint">Can be held by</span>
                  <div role="group" aria-labelledby={id("holders")} style={{ display: "flex", gap: "8px 20px", flexWrap: "wrap" }}>
                    {HOLDERS.map(([holder, name]) => (
                      <label key={holder} style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 0" }}>
                        <input type="checkbox" checked={row.holders.includes(holder)} disabled={holder === "participant" && row.type === CATALOG_ONLY}
                          required={row.holders.length === 0}
                          onInvalid={(e) => e.currentTarget.setCustomValidity("Choose at least one holder")}
                          onChange={(e) => {
                            e.currentTarget.closest("[role=group]")?.querySelectorAll("input").forEach((i) => i.setCustomValidity(""));
                            setRow(row.key, { holders: e.target.checked ? [...row.holders, holder] : row.holders.filter((h) => h !== holder) });
                          }} />
                        {name}
                      </label>
                    ))}
                  </div>
                  {row.type === CATALOG_ONLY && <span className="form-hint">Its holder sees every offer, so participants cannot have it.</span>}
                </div>
                <div className="form-field">
                  <label htmlFor={id("issuer")}>Issuer DID{fromHub && " (this hub)"}</label>
                  <input id={id("issuer")} value={row.issuer} required pattern={DID} title="A DID, e.g. did:web:issuer.example.org" list="issuers"
                    autoCapitalize="none" spellCheck={false} onChange={(e) => setRow(row.key, { issuer: e.target.value.trim() })} />
                </div>
                <div className="form-field">
                  <label htmlFor={id("schema")}>Schema URL{fromHub && " (optional)"}</label>
                  <input id={id("schema")} value={row.schemaUrl} required={!fromHub} pattern={IRI} title="The credential's id in its issuer's metadata"
                    autoCapitalize="none" spellCheck={false} onChange={(e) => setRow(row.key, { schemaUrl: e.target.value.trim() })} />
                </div>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" style={{ marginTop: "12px" }} disabled={draft.rows.length === 1}
                aria-label={`Remove ${row.type || "new credential"}`}
                onClick={() => setDraft({ ...draft, rows: draft.rows.filter((r) => r.key !== row.key) })}>
                Remove
              </button>
            </fieldset>
          );
        })}

        <div role="status">{notice && <div className="success-banner">{notice}</div>}</div>
        <div role="alert">{error && <div className="error-banner">{error}</div>}</div>

        <div style={{ display: "flex", gap: "12px", flexWrap: "wrap" }}>
          <button type="submit" className="btn btn-primary" disabled={busy || !dirty}>{busy ? "Saving..." : "Save changes"}</button>
          <button type="button" className="btn btn-secondary" onClick={() => setDraft({ ...draft, rows: [...draft.rows, emptyRow()] })}>Add credential</button>
          {dirty && <button type="button" className="btn btn-secondary" onClick={() => setDraft(toDraft(saved))}>Discard</button>}
          {!saved.default && <button type="button" className="btn btn-secondary" onClick={() => setResetting(true)}>Reset to default</button>}
        </div>
      </form>

      {resetting && (
        <div className="modal-overlay">
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="reset-title">
            <h3 id="reset-title">Reset to default</h3>
            <p>Your changes are deleted and the default of this hub's profile applies.</p>
            <div className="modal-actions">
              <button type="button" className="btn btn-danger" disabled={busy} onClick={() => change(api.resetDataspace, "The default applies again.")}>Reset</button>
              <button type="button" className="btn btn-secondary" onClick={() => setResetting(false)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
