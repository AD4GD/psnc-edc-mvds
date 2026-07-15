import { useState, useEffect, useCallback } from "react";
import { Navigate } from "react-router-dom";
import { useApi, type Connector, type ConnectorInput } from "../api/apiClient";
import { useAuth } from "../auth/AuthContext";
import { DataTable } from "../components/DataTable";

const emptyForm: ConnectorInput = {
  name: "",
  did: "",
  participant_context_id: "",
  dsp_url: "",
  identity_hub_url: "",
  visible_in_catalog: false,
};

export function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Connector | null>(null);
  const [form, setForm] = useState<ConnectorInput>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [deleting, setDeleting] = useState<Connector | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const api = useApi();
  const { user } = useAuth();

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

  useEffect(() => { fetchConnectors(); }, [fetchConnectors]);

  const update = <K extends keyof ConnectorInput>(key: K, value: ConnectorInput[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const openAdd = () => {
    setEditing(null);
    setForm(emptyForm);
    setFormError("");
    setShowForm(true);
  };

  const openEdit = (c: Connector) => {
    setEditing(c);
    setForm({
      name: c.name,
      did: c.did,
      participant_context_id: c.participant_context_id,
      dsp_url: c.dsp_url,
      identity_hub_url: c.identity_hub_url ?? "",
      visible_in_catalog: c.visible_in_catalog,
    });
    setFormError("");
    setShowForm(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError("");
    try {
      const payload: ConnectorInput = {
        ...form,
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
      render: (c: Connector) => c.name,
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
      render: (c: Connector) => (
        <a href={c.dsp_url} target="_blank" rel="noopener noreferrer">{c.dsp_url}</a>
      ),
    },
    {
      header: "Federated Catalog",
      stopPropagation: true,
      render: (c: Connector) => (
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
    {
      header: "Actions",
      stopPropagation: true,
      render: (c: Connector) => (
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          <button className="btn btn-secondary btn-sm" onClick={() => openEdit(c)}>Edit</button>
          <button className="btn btn-danger btn-sm" onClick={() => setDeleting(c)}>Delete</button>
        </div>
      ),
    },
  ];

  // Connectors are participant self-service — admins manage participants, not connectors.
  if (user?.is_admin) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <>
      <DataTable
        title="Connectors"
        columns={columns}
        rows={connectors}
        keyFn={(c) => c.id}
        loading={loading}
        error={error || actionError}
        emptyMessage="No connectors registered yet. Add your first connector to request credentials and appear in the federated catalog."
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
                  onChange={(e) => update("did", e.target.value)}
                  placeholder="did:web:your-ih:participant-name"
                />
              </div>
              <div className="form-field">
                <label>Participant Context ID *</label>
                <input
                  required
                  value={form.participant_context_id}
                  onChange={(e) => update("participant_context_id", e.target.value)}
                  placeholder="e.g. piotr"
                />
              </div>
              <div className="form-field">
                <label>DSP URL *</label>
                <input
                  required
                  type="url"
                  value={form.dsp_url}
                  onChange={(e) => update("dsp_url", e.target.value)}
                  placeholder="https://your-connector/api/dsp"
                />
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
              {formError && <div className="error-banner">{formError}</div>}
              <div className="modal-actions">
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? "Saving…" : editing ? "Save changes" : "Add connector"}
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
    </>
  );
}
