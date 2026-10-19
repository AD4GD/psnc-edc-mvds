import { useState, useEffect, useCallback } from "react";
import { useApi, type FcTarget } from "../api/apiClient";
import { DataTable } from "../components/DataTable";

/** Read-only: in SAGE the catalog resolves its targets from the iSHARE Participant Registry. */
export function FederatedCatalogPage() {
  const [targets, setTargets] = useState<FcTarget[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const api = useApi();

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
  ];

  return (
    <>
      <p className="text-muted" style={{ fontSize: "13px", maxWidth: "80ch" }}>
        Connectors the Federated Catalog crawls. They come from the iSHARE Participant Registry:
        active ServiceProvider parties of this data space tagged <code>connector</code>, with a
        capabilities URL. To add or remove one, change its Participant Registry entry.
      </p>

      <DataTable
        title="Federated Catalog"
        columns={columns}
        rows={targets}
        keyFn={(t) => t.id}
        loading={loading}
        error={error}
        emptyMessage="The catalog resolved no targets from the Participant Registry."
        onRefresh={fetchTargets}
      />
    </>
  );
}
