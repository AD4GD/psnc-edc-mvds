import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../api/apiClient";
import { HolderCredentials, needsAttention, useHolderCredentials } from "../components/HolderCredentials";

/** The Federated Catalog's own credentials, which it presents when it crawls connectors. */
export function CatalogCredentialsPage() {
  const api = useApi();
  const credentials = useHolderCredentials({
    state: api.getCatalogCredentials,
    order: api.orderCatalogCredentials,
    orderStatus: api.getCatalogOrderStatus,
    remove: api.deleteCatalogCredential,
  });
  const { state, loading, loadState, order, ordering } = credentials;

  useEffect(() => {
    loadState();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rows = state?.credentials ?? [];
  const due = rows.filter(needsAttention).map((r) => r.type);

  return (
    <div className="page page-wide">
      <p><Link to="/admin/federated-catalog">← Federated Catalog</Link></p>
      <h1>Catalog credentials</h1>
      <p className="subtitle">{state ? <code>{state.holder_did}</code> : loading ? "Loading..." : null}</p>
      <p className="text-muted" style={{ fontSize: "13px" }}>
        The catalog presents them to every connector it reads offers from. The hub renews its own before they expire.
      </p>

      <HolderCredentials credentials={credentials} holder="catalog"
        actions={
          <>
            <button className="btn btn-secondary" onClick={() => order(rows.map((r) => r.type))} disabled={ordering || loading}>Renew all</button>
            <button className="btn btn-primary" onClick={() => order(due)} disabled={ordering || loading || due.length === 0}
              title={due.length ? `Issues ${due.join(", ")}` : "No credential is missing, expired or revoked"}>
              {ordering ? "Working..." : "Issue missing"}
            </button>
          </>
        } />
    </div>
  );
}
