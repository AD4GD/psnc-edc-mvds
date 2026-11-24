import { useState, useEffect, useCallback } from "react";
import { useApi, type FcTarget } from "../api/apiClient";
import { useAuth } from "../auth/AuthContext";
import { DataTable } from "../components/DataTable";

/** Read-only with iSHARE onboarding: the catalog resolves its targets from the Participant Registry. */

export function FederatedCatalogPage() {
  const [targets, setTargets] = useState<FcTarget[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [removing, setRemoving] = useState<FcTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const [credentialBusy, setCredentialBusy] = useState(false);
  const [credentialNotice, setCredentialNotice] = useState("");
  const [credentialError, setCredentialError] = useState("");
  const api = useApi();
  const { user } = useAuth();
  const readOnly = user?.onboarding_mode === "ishare";

  const fetchTargets = useCallback(async () => {
    try {
      setLoading(true);
      const data = await api.getFcTargets();
      setTargets(data);
      setError("");
    } catch (err: any) {
      setError(err.message || "Failed to load Federated Catalog targets");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchTargets();
  }, [fetchTargets]);

  const handleRemove = async () => {
    if (!removing) return;
    setBusy(true);
    setActionError("");
    try {
      const result = await api.deleteFcTarget(removing.id);
      setRemoving(null);
      setNotice(
        result.visibility_disabled
          ? `Removed from the catalog. Connector "${result.connector_name}" is now hidden - it stays registered in the Data Space Hub.`
          : result.removed_from_catalog
            ? "Removed from the catalog. No stored connector carried this DID."
            : "The catalog had no such entry; nothing to remove.",
      );
      await fetchTargets();
    } catch (err: any) {
      setActionError(err.message || "Failed to remove the catalog entry");
    } finally {
      setBusy(false);
    }
  };

  const handleIssueCredentials = async (force: boolean) => {
    setCredentialBusy(true);
    setCredentialError("");
    setCredentialNotice("");
    try {
      const result = await api.issueFcCredentials(force);
      const issued = result.issued.length ? `issued: ${result.issued.join(", ")}` : "nothing to issue";
      const present = result.already_present.length
        ? `; already present: ${result.already_present.join(", ")}`
        : "";
      const failed = result.failed.length
        ? `; failed: ${result.failed.map((f) => f.credential_type).join(", ")}`
        : "";
      setCredentialNotice(`Catalog credentials - ${issued}${present}${failed}.`);
    } catch (err: any) {
      setCredentialError(err.message || "Failed to issue the catalog credentials");
    } finally {
      setCredentialBusy(false);
    }
  };

  const columns = [
    {
      header: "Participant DID",
      render: (t: FcTarget) => (
        <div>
          <code style={{ fontSize: "0.85em", wordBreak: "break-all" }}>{t.id}</code>
          {/* The catalog defaults a node's name to its id - only show a real one. */}
          {t.name && t.name !== t.id && (
            <div className="text-muted" style={{ fontSize: "0.8em" }}>{t.name}</div>
          )}
        </div>
      ),
    },
    {
      header: "DSP URL",
      render: (t: FcTarget) => (
        <a href={t.url} target="_blank" rel="noopener noreferrer">
          {t.url}
        </a>
      ),
    },
    {
      header: "Hub connector",
      render: (t: FcTarget) =>
        t.connector ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
              {t.connector.name}
              {t.connector.is_virtual && <span className="badge badge-participant">managed</span>}
            </span>
            <span className="text-muted" style={{ fontSize: "0.8em" }}>
              {t.connector.participant_name}
            </span>
            {/* The hub says hidden while the crawler still visits it - a failed sync. */}
            {!readOnly && !t.connector.visible_in_catalog && (
              <span className="badge badge-rejected">out of sync: hidden in hub</span>
            )}
          </div>
        ) : (
          <span className="text-muted" style={{ fontSize: "0.85em" }}>Not registered in the hub</span>
        ),
    },
    {
      header: "Protocols",
      render: (t: FcTarget) =>
        t.supportedProtocols && t.supportedProtocols.length > 0
          ? t.supportedProtocols.join(", ")
          : "-",
    },
    ...(readOnly
      ? []
      : [
          {
            header: "Actions",
            stopPropagation: true,
            render: (t: FcTarget) => (
              <button className="btn btn-danger btn-sm" onClick={() => setRemoving(t)}>
                Delete
              </button>
            ),
          },
        ]),
  ];

  return (
    <>
      {notice && (
        <div className="success-banner" style={{ marginBottom: "1rem" }}>
          {notice}
        </div>
      )}

      {user?.is_admin && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "1rem",
              flexWrap: "wrap",
            }}
          >
            <div>
              <h3>Catalog credentials</h3>
              <p className="text-muted" style={{ margin: "0.25rem 0 0", fontSize: "13px", maxWidth: "70ch" }}>
                The catalog presents its own credentials when it crawls connectors. Issue the ones
                it is missing, or renew all of them before they expire.
              </p>
            </div>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                className="btn btn-primary"
                onClick={() => handleIssueCredentials(false)}
                disabled={credentialBusy}
              >
                {credentialBusy ? "Working..." : "Issue missing"}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => handleIssueCredentials(true)}
                disabled={credentialBusy}
              >
                Renew all
              </button>
            </div>
          </div>
          {credentialNotice && (
            <div className="success-banner" style={{ marginTop: "0.75rem" }}>
              {credentialNotice}
            </div>
          )}
          {credentialError && (
            <div className="error-banner" style={{ marginTop: "0.75rem" }}>
              {credentialError}
            </div>
          )}
        </div>
      )}

      {readOnly && (
        <p className="text-muted" style={{ fontSize: "13px", maxWidth: "80ch" }}>
          Connectors the Federated Catalog crawls. They come from the iSHARE Participant Registry:
          active ServiceProvider parties of this data space tagged <code>connector</code>, with a
          capabilities URL. To add or remove one, change its Participant Registry entry.
        </p>
      )}

      <DataTable
        title="Federated Catalog"
        columns={columns}
        rows={targets}
        keyFn={(t) => t.id}
        loading={loading}
        error={error || actionError}
        emptyMessage={
          readOnly
            ? "The catalog resolved no targets from the Participant Registry."
            : "No targets found in the Federated Catalog."
        }
        onRefresh={fetchTargets}
      />

      {removing && (
        <div className="modal-overlay">
          <div className="modal">
            <h3>Delete catalog entry</h3>
            <p>
              The catalog stops crawling{" "}
              <code style={{ wordBreak: "break-all" }}>{removing.id}</code>, so its assets
              disappear from every participant's catalog view.
            </p>
            {removing.connector ? (
              <p>
                Connector <strong>{removing.connector.name}</strong> (
                {removing.connector.participant_name}) is switched to hidden in the Data Space
                Hub. The connector, its participant and its credentials are kept
                {removing.connector.is_virtual
                  ? " - this is a managed connector, so only its owner can make it visible again by re-registering."
                  : " - its owner can make it visible again from their Connectors page."}
              </p>
            ) : (
              <p className="text-muted">
                No connector in the Data Space Hub carries this DID, so only the catalog entry
                is removed.
              </p>
            )}
            {actionError && <div className="error-banner">{actionError}</div>}
            <div className="modal-actions">
              <button className="btn btn-danger" onClick={handleRemove} disabled={busy}>
                {busy ? "Deleting..." : "Delete"}
              </button>
              <button
                className="btn btn-secondary"
                onClick={() => setRemoving(null)}
                disabled={busy}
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
