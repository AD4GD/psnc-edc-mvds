import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useApi, type Connector } from "../api/apiClient";

function Row({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return (
    <div className="detail-row">
      <span className="detail-label">{label}</span>
      <span className="detail-value">{value}</span>
    </div>
  );
}

export function DashboardPage() {
  const { user, logout } = useAuth();
  const api = useApi();
  const [showOffboardConfirm, setShowOffboardConfirm] = useState(false);
  const [offboardReason, setOffboardReason] = useState("");
  const [offboardError, setOffboardError] = useState("");
  const [offboarding, setOffboarding] = useState(false);
  // The auth context caches the participant from login time, so connectors
  // registered afterwards would be missing - fetch them fresh.
  const [freshConnectors, setFreshConnectors] = useState<Connector[] | null>(null);

  useEffect(() => {
    if (user?.participant && !user.is_admin) {
      api.listMyConnectors().then(setFreshConnectors).catch(() => {});
    }
  }, [user?.participant?.id]);

  const handleSelfOffboard = async () => {
    setOffboarding(true);
    setOffboardError("");
    try {
      await api.offboardSelf(offboardReason || undefined);
      logout();
    } catch (err: any) {
      setOffboardError(err.message || "Offboarding failed");
      setOffboarding(false);
    }
  };

  if (!user) {
    return <div className="page"><p>Loading...</p></div>;
  }

  const p = user.participant;
  const connectors = freshConnectors ?? p?.connectors ?? [];
  const loc = p?.location;

  // Build address string from all available parts
  const addressLine = loc
    ? [loc.street, loc.building_number].filter(Boolean).join(" ")
    : null;
  const cityLine = loc
    ? [loc.postal_code, loc.city].filter(Boolean).join(" ")
    : null;

  return (
    <div className="page">
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h1 style={{ margin: 0 }}>{p?.full_name ?? user.name ?? user.preferred_username}</h1>
        {user.is_external && (
          <span className="badge badge-external">Participants Registry User</span>
        )}
      </div>
      {user.is_external && (
        <p className="subtitle">
          You're signed in from the Participants Registry. Your organization isn't onboarded as a
          Data Space participant, so profile details may be limited.
        </p>
      )}

      {showOffboardConfirm && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>⚠️ Leave Data Space</h3>
            <p>
              This will permanently remove <strong>{p?.full_name ?? "your organization"}</strong> from
              the Data Space. Your portal access will be revoked immediately.
            </p>
            <div className="form-field">
              <label>Reason (optional)</label>
              <input
                value={offboardReason}
                onChange={(e) => setOffboardReason(e.target.value)}
                placeholder="e.g. No longer needed..."
              />
            </div>
            {offboardError && <div className="error-banner">{offboardError}</div>}
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={handleSelfOffboard} disabled={offboarding}>
                {offboarding ? "Removing..." : "Confirm - Leave Data Space"}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => { setShowOffboardConfirm(false); setOffboardReason(""); setOffboardError(""); }}
                disabled={offboarding}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <h3>🏢 Organization</h3>
        <div className="detail-grid">
          <Row label="Full Name"   value={p?.full_name} />
          <Row label="Short Name"  value={p?.name} />
          <Row label="VAT Number"  value={p?.VAT_number} />
          <Row label="Email"       value={p?.email ?? user.email} />
          {loc && (
            <>
              <Row label="Country"       value={loc.country} />
              <Row label="City"          value={cityLine} />
              <Row label="Street"        value={addressLine} />
            </>
          )}
        </div>
      </div>

      {!user.is_admin && p && (
      <div className="card">
        <h3>🔌 Connectors</h3>
        {connectors.length === 0 ? (
          <p className="text-muted" style={{ fontSize: "13px", marginBottom: "12px" }}>
            No connectors registered yet.
          </p>
        ) : (
          connectors.slice(0, 2).map((c) => (
            <div className="detail-grid" key={c.id} style={{ marginBottom: "12px" }}>
              <Row label="Name" value={c.name} />
              <div className="detail-row">
                <span className="detail-label">DID</span>
                <span className="detail-value">
                  <code style={{ fontSize: "0.85em", wordBreak: "break-all" }}>{c.did}</code>
                </span>
              </div>
              <div className="detail-row">
                <span className="detail-label">DSP URL</span>
                <span className="detail-value">
                  {c.dsp_url ? (
                    <a href={c.dsp_url} target="_blank" rel="noopener noreferrer">{c.dsp_url}</a>
                  ) : (
                    <span className="text-muted">-</span>
                  )}
                </span>
              </div>
              {user.onboarding_mode !== "ishare" && (
                <div className="detail-row">
                  <span className="detail-label">Federated Catalog</span>
                  <span className="detail-value">
                    {c.visible_in_catalog
                      ? <span className="badge badge-onboarded">visible</span>
                      : <span className="text-muted">hidden</span>}
                  </span>
                </div>
              )}
            </div>
          ))
        )}
        {connectors.length > 2 && (
          <Link to="/connectors" className="text-muted" style={{ fontSize: "13px", display: "block", marginBottom: "12px" }}>
            ...{connectors.length - 2} more
          </Link>
        )}
        <Link to="/connectors" className="btn btn-secondary btn-sm">Manage connectors</Link>
      </div>
      )}

      <div className="card">
        <h3>⚠️ Leave Data Space</h3>
        <p className="text-muted" style={{ fontSize: "13px", marginBottom: "12px" }}>
          Permanently removes your organization and revokes all access.
        </p>
        <button className="btn btn-danger btn-sm" onClick={() => setShowOffboardConfirm(true)}>
          Leave Data Space
        </button>
      </div>
    </div>
  );
}
