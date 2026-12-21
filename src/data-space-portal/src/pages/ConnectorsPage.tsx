import { useState, useEffect, useCallback } from "react";
import { Link, Navigate } from "react-router-dom";
import {
  useApi,
  type Connector,
  type ConnectorInput,
  type IShareIdentityInput,
  type VirtualConnectorInfo,
} from "../api/apiClient";
import { deriveParticipantContextId, isCompleteDidWeb } from "../api/did";
import { useAuth } from "../auth/AuthContext";
import { DataTable } from "../components/DataTable";
import { IShareIdentityForm } from "../components/IShareIdentityForm";

const emptyForm: ConnectorInput = {
  name: "",
  did: "",
  participant_context_id: "",
  dsp_url: "",
  identity_hub_url: "",
  visible_in_catalog: false,
};

/**
 * Password line of the virtual-connector card. The connector realm has self-service
 * reset disabled, so a lost password means offboard + register again in every state.
 */
function VcPasswordHint({ info }: { info: VirtualConnectorInfo }) {
  // Keycloak forces the change during the dashboard sign-in, so the link is the
  // dashboard itself - there is no separate "set your password" page to send them to.
  const signIn = (label: string) =>
    info.dashboard_url ? (
      <a href={info.dashboard_url} target="_blank" rel="noopener noreferrer">{label}</a>
    ) : (
      <span>{label}</span>
    );

  const body =
    info.password_temporary === true ? (
      <>
        📧 Temporary password emailed - {signIn("sign in once")} to set your own.
        Lost the email? Offboard and register again.
      </>
    ) : info.password_temporary === false ? (
      <>🔒 Set by you at first sign-in - not stored here. Lost it? Offboard and register again.</>
    ) : (
      <>🔒 Not stored here. Lost it? Offboard and register again.</>
    );

  return <span className="text-muted" style={{ fontSize: "12px" }}>{body}</span>;
}

const DAY_MS = 24 * 60 * 60 * 1000;
/** Renewing an iSHARE certificate takes a CA, so the warning starts well before expiry. */
const CERT_EXPIRY_WARNING_DAYS = 30;

function CertificateValidity({ expiresAt }: { expiresAt?: string | null }) {
  if (!expiresAt) return null;
  const expires = new Date(expiresAt);
  // eslint-disable-next-line react-hooks/purity -- a day-granularity badge; re-reading the clock on re-render is the point
  const days = Math.floor((expires.getTime() - Date.now()) / DAY_MS);
  const date = expires.toLocaleDateString();
  if (days < 0) return <span className="badge badge-rejected">certificate expired {date}</span>;
  if (days <= CERT_EXPIRY_WARNING_DAYS) {
    return <span className="badge badge-requested">certificate expires {date}</span>;
  }
  return <span className="text-muted" style={{ fontSize: "12px" }}>valid until {date}</span>;
}

export function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Connector | null>(null);
  const [form, setForm] = useState<ConnectorInput>(emptyForm);
  // Once the user edits the context id by hand, stop auto-deriving it from the DID.
  const [pcidTouched, setPcidTouched] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [deleting, setDeleting] = useState<Connector | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  // Self-registration in the dataspace's virtual connector.
  const [vcInfo, setVcInfo] = useState<VirtualConnectorInfo | null>(null);
  const [showVcReg, setShowVcReg] = useState(false);
  const [vcLogin, setVcLogin] = useState("");
  const [vcVisible, setVcVisible] = useState(false);
  const [vcSaving, setVcSaving] = useState(false);
  const [vcError, setVcError] = useState("");
  const [vcCopied, setVcCopied] = useState("");
  const [vcNotice, setVcNotice] = useState("");
  const [vcNoticeError, setVcNoticeError] = useState(false);
  const [vcOffboarding, setVcOffboarding] = useState(false);
  const [confirmOffboard, setConfirmOffboard] = useState(false);
  // iSHARE identity: optional at registration, and settable/rotatable afterwards.
  const [vcWantsIshare, setVcWantsIshare] = useState(false);
  // null while the form is incomplete - it doubles as the submit guard.
  const [vcIshare, setVcIshare] = useState<IShareIdentityInput | null>(null);
  const [showIshare, setShowIshare] = useState(false);
  const [ishareInput, setIshareInput] = useState<IShareIdentityInput | null>(null);
  const [ishareSaving, setIshareSaving] = useState(false);
  const [ishareError, setIshareError] = useState("");
  const [confirmRemoveIshare, setConfirmRemoveIshare] = useState(false);
  const api = useApi();
  const { user } = useAuth();
  const ishare = user?.onboarding_mode === "ishare";

  const fetchVcInfo = useCallback(async () => {
    try {
      setVcInfo(await api.getVirtualConnectorRegistration());
    } catch {
      setVcInfo({ registered: false });
    }
  }, []);

  const fetchConnectors = useCallback(async () => {
    try {
      setLoading(true);
      setConnectors(await api.listMyConnectors());
      setError("");
    } catch (err: any) {
      setError(err.message || "Failed to load connectors");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchConnectors(); fetchVcInfo(); }, [fetchConnectors, fetchVcInfo]);

  const update = <K extends keyof ConnectorInput>(key: K, value: ConnectorInput[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const openAdd = () => {
    setEditing(null);
    setForm(emptyForm);
    setPcidTouched(false);
    setFormError("");
    setShowForm(true);
  };

  const openEdit = (c: Connector) => {
    setEditing(c);
    setForm({
      name: c.name,
      did: c.did,
      participant_context_id: c.participant_context_id,
      dsp_url: c.dsp_url ?? "",
      identity_hub_url: c.identity_hub_url ?? "",
      visible_in_catalog: c.visible_in_catalog,
    });
    // Preserve the stored id on edit - never silently re-derive an existing context's id.
    setPcidTouched(true);
    setFormError("");
    setShowForm(true);
  };

  // Auto-fill the context id from the DID only once a complete did:web is
  // entered (e.g. pasted) - not while it's being typed - and only until the
  // user overrides it by hand.
  const handleDidChange = (did: string) => {
    setForm((prev) => ({
      ...prev,
      did,
      participant_context_id: pcidTouched
        ? prev.participant_context_id
        : (isCompleteDidWeb(did) ? deriveParticipantContextId(did) : ""),
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError("");
    try {
      const payload: ConnectorInput = {
        ...form,
        participant_context_id: form.participant_context_id?.trim() || undefined,
        dsp_url: form.visible_in_catalog ? form.dsp_url : (form.dsp_url?.trim() || undefined),
        identity_hub_url: form.identity_hub_url || undefined,
      };
      if (editing) {
        await api.updateConnector(editing.id, payload);
      } else {
        await api.createConnector(payload);
      }
      setShowForm(false);
      await fetchConnectors();
    } catch (err: any) {
      setFormError(err.message || "Failed to save connector");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleVisibility = async (c: Connector) => {
    setTogglingId(c.id);
    setActionError("");
    try {
      await api.updateConnector(c.id, { visible_in_catalog: !c.visible_in_catalog });
      await fetchConnectors();
    } catch (err: any) {
      setActionError(err.message || "Failed to update catalog visibility");
    } finally {
      setTogglingId(null);
    }
  };

  // Company name -> a valid context id: spaces become '-', drop unsupported chars.
  const slugifyCompany = (name: string) =>
    name.trim().replace(/\s+/g, "-").replace(/[^A-Za-z0-9._-]/g, "");

  const openVcReg = () => {
    setVcLogin(slugifyCompany(user?.participant?.name ?? ""));
    setVcVisible(false);
    setVcWantsIshare(false);
    setVcIshare(null);
    setVcError("");
    setShowVcReg(true);
  };

  const handleVcRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    const login = vcLogin.trim();
    if (!login) return;
    setVcSaving(true);
    setVcError("");
    try {
      // With iSHARE, catalog visibility comes from the Participant Registry, not from the hub.
      const res = await api.registerVirtualConnector(
        login,
        ishare ? false : vcVisible,
        (ishare && vcWantsIshare && vcIshare) || undefined,
      );
      setShowVcReg(false);
      if (res.credentials_emailed) {
        setVcNoticeError(false);
        setVcNotice(
          `Your connector credentials were emailed to ${res.credentials_emailed_to}. ` +
            "The password is temporary - sign in once to set your own.",
        );
      } else {
        setVcNoticeError(true);
        setVcNotice("Registered, but we couldn't email your credentials. Offboard and retry, or contact an admin.");
      }
      await Promise.all([fetchConnectors(), fetchVcInfo()]);
    } catch (err: any) {
      setVcError(err.message || "Registration failed");
    } finally {
      setVcSaving(false);
    }
  };

  const handleOffboard = async () => {
    setVcOffboarding(true);
    setActionError("");
    try {
      await api.offboardVirtualConnector();
      setConfirmOffboard(false);
      setVcNotice("");
      await Promise.all([fetchConnectors(), fetchVcInfo()]);
    } catch (err: any) {
      setActionError(err.message || "Offboard failed");
    } finally {
      setVcOffboarding(false);
    }
  };

  const openIshare = () => {
    setIshareInput(null);
    setIshareError("");
    setShowIshare(true);
  };

  const handleIshareSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ishareInput) return;
    setIshareSaving(true);
    setIshareError("");
    try {
      await api.setIshareIdentity(ishareInput);
      setShowIshare(false);
      await fetchVcInfo();
    } catch (err: any) {
      setIshareError(err.message || "Could not store the iSHARE identity");
    } finally {
      setIshareSaving(false);
    }
  };

  const handleIshareRemove = async () => {
    setIshareSaving(true);
    setActionError("");
    try {
      await api.removeIshareIdentity();
      setConfirmRemoveIshare(false);
      await fetchVcInfo();
    } catch (err: any) {
      setActionError(err.message || "Could not remove the iSHARE identity");
    } finally {
      setIshareSaving(false);
    }
  };

  const copyVc = (text: string, key: string) => {
    navigator.clipboard.writeText(text);
    setVcCopied(key);
    setTimeout(() => setVcCopied(""), 2000);
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setActionError("");
    try {
      await api.deleteConnector(deleting.id);
      setDeleting(null);
      await fetchConnectors();
    } catch (err: any) {
      setActionError(err.message || "Failed to delete connector");
      setDeleting(null);
    }
  };

  const columns = [
    {
      header: "Name",
      render: (c: Connector) => (
        <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
          {c.name}
          {c.is_virtual && <span className="badge badge-participant">managed</span>}
        </span>
      ),
    },
    {
      header: "DID",
      render: (c: Connector) => (
        <code style={{ fontSize: "0.8em", wordBreak: "break-all" }}>{c.did}</code>
      ),
    },
    {
      header: "Context ID",
      render: (c: Connector) => c.participant_context_id,
    },
    {
      header: "DSP URL",
      render: (c: Connector) =>
        c.dsp_url ? (
          <a href={c.dsp_url} target="_blank" rel="noopener noreferrer">{c.dsp_url}</a>
        ) : (
          <span className="text-muted">-</span>
        ),
    },
    ...(ishare
      ? []
      : [
          {
            header: "Federated Catalog",
            stopPropagation: true,
            render: (c: Connector) =>
              c.is_virtual ? (
                // Managed connector - visibility is set at registration, not toggleable here.
                c.visible_in_catalog ? (
                  <span className="badge badge-onboarded">visible</span>
                ) : (
                  <span className="text-muted" style={{ fontSize: "0.85em" }}>hidden</span>
                )
              ) : (
                <label style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={c.visible_in_catalog}
                    disabled={togglingId === c.id}
                    onChange={() => handleToggleVisibility(c)}
                  />
                  {c.visible_in_catalog ? (
                    <span className="badge badge-onboarded">visible</span>
                  ) : (
                    <span className="text-muted" style={{ fontSize: "0.85em" }}>hidden</span>
                  )}
                </label>
              ),
          },
        ]),
    {
      header: "Actions",
      stopPropagation: true,
      render: (c: Connector) => (
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
          {ishare && <Link to={`/connectors/${c.id}`} className="btn btn-primary btn-sm">Credentials</Link>}
          {c.is_virtual ? (
            <span className="text-muted" style={{ fontSize: "0.85em" }}>
              Managed - offboard above
            </span>
          ) : (
            <>
              <button className="btn btn-secondary btn-sm" onClick={() => openEdit(c)}>Edit</button>
              <button className="btn btn-danger btn-sm" onClick={() => setDeleting(c)}>Delete</button>
            </>
          )}
        </div>
      ),
    },
  ];

  // Connectors are participant self-service - admins manage participants, not connectors.
  if (user?.is_admin) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <>
      <div
        className="card"
        style={{
          maxWidth: "960px",
          marginBottom: "1.25rem",
          background: "linear-gradient(135deg, #346bea22, #7c3aed22)",
          border: "1px solid #346bea55",
        }}
      >
        {vcInfo?.registered ? (
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
              <div style={{ fontSize: "28px", lineHeight: 1 }}>☁️</div>
              <h3 style={{ margin: 0 }}>Registered in the virtual connector</h3>
              <span className="badge badge-onboarded">active</span>
              {vcInfo.visible_in_catalog && <span className="badge badge-participant">in catalog</span>}
            </div>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "max-content 1fr",
                gap: "6px 16px",
                margin: "14px 0",
                fontSize: "13px",
                alignItems: "center",
              }}
            >
              {/* No fallback URL portal-side: a dead link is worse than no row. */}
              {vcInfo.dashboard_url && (
                <>
                  <span className="text-muted">Dashboard</span>
                  <span style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <a
                      href={vcInfo.dashboard_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ wordBreak: "break-all" }}
                    >
                      {vcInfo.dashboard_url}
                    </a>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => copyVc(vcInfo.dashboard_url ?? "", "dashboard")}
                    >
                      {vcCopied === "dashboard" ? "✓ Copied" : "Copy"}
                    </button>
                  </span>
                </>
              )}

              <span className="text-muted">Connector login</span>
              <span style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <code>{vcInfo.keycloak_username}</code>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => copyVc(vcInfo.keycloak_username ?? "", "login")}
                >
                  {vcCopied === "login" ? "✓ Copied" : "Copy"}
                </button>
              </span>

              <span className="text-muted">Password</span>
              <VcPasswordHint info={vcInfo} />

              <span className="text-muted">DID</span>
              <code style={{ wordBreak: "break-all" }}>{vcInfo.did}</code>

              <span className="text-muted">Participant context id</span>
              <code>{vcInfo.participant_context_id}</code>

              <span className="text-muted">DSP endpoint</span>
              <code style={{ wordBreak: "break-all" }}>{vcInfo.dsp_endpoint}</code>

              {ishare && (
                <>
                  <span className="text-muted">iSHARE identity</span>
                  <span style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    {vcInfo.ishare ? (
                      <>
                        <code>{vcInfo.ishare.client_id}</code>
                        <CertificateValidity expiresAt={vcInfo.ishare.certificate_expires_at} />
                        <button className="btn btn-secondary btn-sm" onClick={openIshare}>
                          Replace certificate
                        </button>
                        <button className="btn btn-secondary btn-sm" onClick={() => setConfirmRemoveIshare(true)}>
                          Remove
                        </button>
                      </>
                    ) : (
                      <>
                        <span className="text-muted" style={{ fontSize: "12px" }}>
                          Not set - the connector acts as the data space's own iSHARE party.
                        </span>
                        <button className="btn btn-secondary btn-sm" onClick={openIshare}>
                          Set up
                        </button>
                  </>
                )}
              </span>
                </>
              )}
            </div>
            {vcNotice && (
              <div className={vcNoticeError ? "error-banner" : "success-banner"} style={{ marginBottom: "12px" }}>
                {vcNotice}
              </div>
            )}
            <button
              className="btn btn-danger"
              onClick={() => setConfirmOffboard(true)}
            >
              Offboard
            </button>
          </div>
        ) : (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "16px",
              flexWrap: "wrap",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
              <div style={{ fontSize: "32px", lineHeight: 1 }}>☁️</div>
              <div>
                <h3 style={{ margin: "0 0 4px" }}>
                  Register in the dataspace's virtual connector
                  <span className="badge badge-participant" style={{ marginLeft: "8px" }}>managed</span>
                </h3>
                <p className="text-muted" style={{ margin: 0, fontSize: "13px", maxWidth: "62ch" }}>
                  No infrastructure required - we provision a participant context in the shared connector
                  and its Identity Hub, issue your credentials, and create your connector login. You only
                  pick an identifier.
                </p>
              </div>
            </div>
            <button className="btn btn-primary" onClick={openVcReg} disabled={vcInfo === null}>
              Register now
            </button>
          </div>
        )}
      </div>

      <DataTable
        title="Connectors"
        columns={columns}
        rows={connectors}
        keyFn={(c) => c.id}
        loading={loading}
        error={error || actionError}
        emptyMessage={
          ishare
            ? "No connectors registered yet. Add your first connector to request credentials."
            : "No connectors registered yet. Add your first connector to request credentials and appear in the federated catalog."
        }
        onRefresh={fetchConnectors}
        headerExtra={
          <button className="btn btn-primary btn-sm" onClick={openAdd}>+ Add connector</button>
        }
      />

      {showForm && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>{editing ? "Edit connector" : "Add connector"}</h3>
            <form onSubmit={handleSubmit} className="form">
              <div className="form-field">
                <label>Name *</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => update("name", e.target.value)}
                  placeholder="e.g. production-connector"
                />
              </div>
              <div className="form-field">
                <label>DID *</label>
                <input
                  required
                  value={form.did}
                  onChange={(e) => handleDidChange(e.target.value)}
                  placeholder="did:web:your-ih:participant-name"
                />
              </div>
              <div className="form-field">
                <label>Participant Context ID</label>
                {/* Dimmed to signal it's auto-derived and not normally edited. */}
                <input
                  value={form.participant_context_id ?? ""}
                  onChange={(e) => { setPcidTouched(true); update("participant_context_id", e.target.value); }}
                  placeholder="filled automatically from your DID"
                  style={{ color: "#8a8d95", background: "#0c0d10" }}
                />
                <small className="text-muted" style={{ fontSize: "12px" }}>
                  The id your Identity Hub uses in credential API paths. Auto-filled from the last
                  segment of your DID - only change it if your Identity Hub uses a different id.
                </small>
              </div>
              <div className="form-field">
                <label>Identity Hub URL</label>
                <input
                  type="url"
                  value={form.identity_hub_url}
                  onChange={(e) => update("identity_hub_url", e.target.value)}
                  placeholder="https://your-ih/api/identity (optional)"
                />
              </div>
              {ishare ? (
                <div className="form-field">
                  <label>DSP URL</label>
                  <input
                    type="url"
                    value={form.dsp_url ?? ""}
                    onChange={(e) => update("dsp_url", e.target.value)}
                    placeholder="https://your-connector/api/dsp (optional)"
                  />
                </div>
              ) : (
                <>
                  <div className="form-field">
                    <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={!!form.visible_in_catalog}
                        onChange={(e) => update("visible_in_catalog", e.target.checked)}
                      />
                      Visible in federated catalog
                    </label>
                  </div>
                  {form.visible_in_catalog && (
                    <div className="form-field">
                      <label>DSP URL *</label>
                      <input
                        required
                        type="url"
                        value={form.dsp_url ?? ""}
                        onChange={(e) => update("dsp_url", e.target.value)}
                        placeholder="https://your-connector/api/dsp"
                      />
                      <small className="text-muted" style={{ fontSize: "12px" }}>
                        Required to register the connector in the Federated Catalog.
                      </small>
                    </div>
                  )}
                </>
              )}
              {formError && <div className="error-banner">{formError}</div>}
              <div className="modal-actions">
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? "Saving..." : editing ? "Save changes" : "Add connector"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowForm(false)}
                  disabled={saving}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {deleting && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Delete connector</h3>
            <p>
              This removes <strong>{deleting.name}</strong>
              {deleting.visible_in_catalog ? " and its federated catalog entry" : ""}. Issued credentials are kept.
            </p>
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={handleDelete}>Delete</button>
              <button className="btn btn-secondary" onClick={() => setDeleting(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {showVcReg && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>☁️ Register in the virtual connector</h3>
            <p className="text-muted" style={{ fontSize: "0.85em" }}>
              Choose an identifier - it becomes your participant context id and the last segment of
              your DID. It must be unique.
            </p>
            <form onSubmit={handleVcRegister} className="form">
              <div className="form-field">
                <label>Participant context id *</label>
                <div style={{ display: "flex", gap: "8px" }}>
                  <input
                    required
                    value={vcLogin}
                    onChange={(e) => setVcLogin(e.target.value)}
                    placeholder="e.g. acme-corp"
                    pattern="[A-Za-z0-9._-]+"
                    minLength={3}
                    maxLength={64}
                    title="3-64 characters; letters, digits, '.', '_' and '-' only"
                    style={{ flex: 1 }}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setVcLogin(crypto.randomUUID())}
                  >
                    🎲 Generate GUID
                  </button>
                </div>
              </div>
              <div className="form-field">
                {ishare ? (
                  <>
                    <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={vcWantsIshare}
                        onChange={(e) => setVcWantsIshare(e.target.checked)}
                      />
                      I am a party in the iSHARE Participant Registry
                    </label>
                    <small className="text-muted" style={{ fontSize: "12px" }}>
                      Only if your organisation has its own EORI and certificate. You can add them later.
                    </small>
                  </>
                ) : (
                  <>
                    <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={vcVisible}
                        onChange={(e) => setVcVisible(e.target.checked)}
                      />
                      Make visible in the federated catalog
                    </label>
                    <small className="text-muted" style={{ fontSize: "12px", wordBreak: "break-all" }}>
                      The DSP URL is constructed automatically - no need to enter one.
                    </small>
                  </>
                )}
              </div>
              {ishare && vcWantsIshare && <IShareIdentityForm onChange={setVcIshare} />}
              {vcError && <div className="error-banner">{vcError}</div>}
              <div className="modal-actions">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={vcSaving || !vcLogin.trim() || (ishare && vcWantsIshare && !vcIshare)}
                >
                  {vcSaving ? "Registering..." : "Register"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowVcReg(false)}
                  disabled={vcSaving}
                >
                  Cancel
                </button>
              </div>
              {vcSaving && (
                <small className="text-muted" style={{ fontSize: "12px" }}>
                  Provisioning the participant context, credentials and login - this may take a few seconds.
                </small>
              )}
            </form>
          </div>
        </div>
      )}

      {showIshare && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>{vcInfo?.ishare ? "Replace the iSHARE certificate" : "Set up your iSHARE identity"}</h3>
            <p className="text-muted" style={{ fontSize: "0.85em" }}>
              Your managed connector signs Participant Registry calls as your own party. The key and
              certificate are stored in the connector's vault, which only it can read.
            </p>
            <form onSubmit={handleIshareSave} className="form">
              <IShareIdentityForm onChange={setIshareInput} />
              {ishareError && <div className="error-banner">{ishareError}</div>}
              <div className="modal-actions">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={ishareSaving || !ishareInput}
                >
                  {ishareSaving ? "Saving..." : "Save"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setShowIshare(false)}
                  disabled={ishareSaving}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {confirmRemoveIshare && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Remove the iSHARE identity</h3>
            <p>
              Your key and certificate are deleted from the connector's vault and
              <strong> {vcInfo?.ishare?.client_id}</strong> stops being used. The connector falls back
              to the data space's own iSHARE party, so other parties no longer see you as the caller.
            </p>
            {actionError && <div className="error-banner">{actionError}</div>}
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={handleIshareRemove} disabled={ishareSaving}>
                {ishareSaving ? "Removing..." : "Remove"}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => setConfirmRemoveIshare(false)}
                disabled={ishareSaving}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {confirmOffboard && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Offboard from the virtual connector</h3>
            <p>
              This permanently removes your participant context from the connector and its Identity
              Hub, your issued credentials, {ishare ? "and" : "the catalog entry, and"} your connector login
              (<code>{vcInfo?.keycloak_username}</code>). You can register again afterwards.
            </p>
            {actionError && <div className="error-banner">{actionError}</div>}
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={handleOffboard} disabled={vcOffboarding}>
                {vcOffboarding ? "Offboarding..." : "Offboard"}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => setConfirmOffboard(false)}
                disabled={vcOffboarding}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
