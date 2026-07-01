import { useState, useEffect, useCallback } from "react";
import { useApi, type IssuedVc, type GeneratedVc } from "../api/apiClient";
import { useAuth } from "../auth/AuthContext";
import { DataTable } from "../components/DataTable";

interface VcForm {
  connector_did: string;
  connector_dsp_url: string;
  identity_hub_identity_url: string;
  identity_hub_api_key: string;
}

const emptyForm: VcForm = {
  connector_did: "",
  connector_dsp_url: "",
  identity_hub_identity_url: "",
  identity_hub_api_key: "",
};
function formatDate(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
}

export function RequestVcPage() {
  const [form, setForm] = useState<VcForm>(emptyForm);
  const [pushToIH, setPushToIH] = useState(true);
  const [submitStatus, setSubmitStatus] = useState<"idle" | "submitting" | "success" | "error">("idle");
  const [message, setMessage] = useState("");
  const [issuedVcs, setIssuedVcs] = useState<IssuedVc[]>([]);
  const [generatedVcs, setGeneratedVcs] = useState<GeneratedVc[]>([]);
  const [pushedToIH, setPushedToIH] = useState(false);
  const [vcsLoading, setVcsLoading] = useState(true);
  const [vcsError, setVcsError] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const api = useApi();
  const { refreshUser, authenticated } = useAuth();

  const fetchVcs = useCallback(async () => {
    // The issued-VCs history is participant-scoped and requires auth.
    if (!authenticated) {
      setVcsLoading(false);
      return;
    }
    try {
      setVcsLoading(true);
      const data = await api.getMyVcs();
      setIssuedVcs([...data].sort((a, b) =>
        new Date(b.issued_at ?? 0).getTime() - new Date(a.issued_at ?? 0).getTime()
      ));
      setVcsError("");
    } catch (err: any) {
      setVcsError(err.message || "Failed to load issued VCs");
    } finally {
      setVcsLoading(false);
    }
  }, [authenticated]);

  useEffect(() => { fetchVcs(); }, [fetchVcs]);

  const update = <K extends keyof VcForm>(key: K, value: string) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitStatus("submitting");
    setMessage("");
    try {
      const payload = {
        connector_did: form.connector_did,
        connector_dsp_url: form.connector_dsp_url,
        identity_hub_identity_url: form.identity_hub_identity_url,
        ...(pushToIH ? { identity_hub_api_key: form.identity_hub_api_key } : {}),
      };
      const result = await api.requestVc(payload);
      setSubmitStatus("success");
      setMessage(result.message || "VCs issued successfully!");
      setPushedToIH(pushToIH);
      setGeneratedVcs(result.credentials ?? []);
      await refreshUser();
      await fetchVcs();
    } catch (err: any) {
      setSubmitStatus("error");
      setMessage(err.message || "VC request failed");
    }
  };

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(id);
      setTimeout(() => setCopied(null), 2000);
    });
  };

  const buildCurl = (vc: IssuedVc): string => {
    const ihUrl = vc.credential_metadata?.connector_dsp_url
      ? vc.credential_storage_ref
      : vc.credential_storage_ref ?? "<IDENTITY_HUB_URL>";
    const did = vc.credential_metadata?.connector_did ?? "<CONNECTOR_DID>";
    const b64did = btoa(did);
    const rawVc = vc.credential_metadata?.raw_vc ?? "{}";
    return `curl -X POST "${ihUrl}/v1alpha/participants/${b64did}/credentials" \\
  -H "x-api-key: <API_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '${rawVc}'`;
  };

  const buildCurlForGenerated = (vc: GeneratedVc): string => {
    const ihUrl = form.identity_hub_identity_url || "<IDENTITY_HUB_URL>";
    const did = vc.connector_did ?? form.connector_did ?? "<CONNECTOR_DID>";
    const b64did = btoa(did);
    return `curl -X POST "${ihUrl}/v1alpha/participants/${b64did}/credentials" \\
  -H "x-api-key: <API_KEY>" \\
  -H "Content-Type: application/json" \\
  -d '${vc.raw_vc}'`;
  };

  const vcColumns = [
    {
      header: "Issued",
      render: (vc: IssuedVc) => vc.issued_at ? formatDate(vc.issued_at) : "—",
    },
    {
      header: "Type",
      render: (vc: IssuedVc) => vc.credential_type ?? "—",
    },
    {
      header: "Connector DID",
      render: (vc: IssuedVc) => (
        <code style={{ fontSize: "0.8em", wordBreak: "break-all" }}>
          {vc.credential_metadata?.connector_did ?? "—"}
        </code>
      ),
    },
    {
      header: "Status",
      render: (vc: IssuedVc) => (
        <span className={`badge ${vc.status === "active" ? "badge-onboarded" : "badge-rejected"}`}>
          {vc.status}
        </span>
      ),
    },
    {
      header: "Actions",
      stopPropagation: true,
      render: (vc: IssuedVc) => (
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          {vc.credential_metadata?.raw_vc && (
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => copyToClipboard(vc.credential_metadata!.raw_vc!, `vc-${vc.id}`)}
            >
              {copied === `vc-${vc.id}` ? "✓ Copied" : "Copy VC"}
            </button>
          )}
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => copyToClipboard(buildCurl(vc), `curl-${vc.id}`)}
          >
            {copied === `curl-${vc.id}` ? "✓ Copied" : "Copy curl"}
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="page">
      <h1>Verifiable Credentials</h1>
      <p className="subtitle">
        Provide your connector and Identity Hub details to request VC issuance and register in the federated catalog.
      </p>

      <form onSubmit={handleSubmit} className="form">
        <fieldset>
          <legend>Connector</legend>
          <div className="form-grid">
            <div className="form-field">
              <label>DSP URL *</label>
              <input
                required
                value={form.connector_dsp_url}
                onChange={(e) => update("connector_dsp_url", e.target.value)}
                placeholder="https://your-connector/api/dsp"
              />
            </div>
          </div>
        </fieldset>

        <fieldset>
          <legend>Identity Hub</legend>
          <div className="form-grid">
            <div className="form-field">
              <label>DID *</label>
              <input
                required
                value={form.connector_did}
                onChange={(e) => update("connector_did", e.target.value)}
                placeholder="did:web:your-ih:participant-name"
              />
            </div>
            <div className="form-field">
              <label>Identity URL *</label>
              <input
                required
                value={form.identity_hub_identity_url}
                onChange={(e) => update("identity_hub_identity_url", e.target.value)}
                placeholder="https://your-ih/api/identity"
              />
            </div>
          </div>
          <div className="form-field" style={{ marginTop: "12px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={pushToIH}
                onChange={(e) => setPushToIH(e.target.checked)}
              />
              Push VCs to Identity Hub
              <span
                title="When enabled, generated VCs are immediately uploaded to your Identity Hub using the API key. Disable if you prefer to manually handle the issued VCs."
                style={{ cursor: "help", color: "var(--color-text-muted, #888)", fontSize: "0.9em", lineHeight: 1 }}
              >
                ℹ️
              </span>
            </label>
          </div>
          {pushToIH && (
            <div className="form-grid" style={{ marginTop: "8px" }}>
              <div className="form-field">
                <label>API Key *</label>
                <input
                  required
                  value={form.identity_hub_api_key}
                  onChange={(e) => update("identity_hub_api_key", e.target.value)}
                  placeholder="super-user API key"
                />
              </div>
            </div>
          )}
        </fieldset>

        {submitStatus === "success" && <div className="success-banner">{message}</div>}
        {submitStatus === "error" && <div className="error-banner">{message}</div>}

        <button type="submit" className="btn btn-primary" disabled={submitStatus === "submitting"}>
          {submitStatus === "submitting" ? "Requesting…" : "Request VCs"}
        </button>
      </form>

      {submitStatus === "success" && pushedToIH && (
        <div style={{ marginTop: "2.5rem" }}>
          <div className="success-banner">
            Your credentials were generated and pushed to your Identity Hub — no further action is needed.
          </div>
        </div>
      )}

      {submitStatus === "success" && !pushedToIH && generatedVcs.length > 0 && (
        <div style={{ marginTop: "2.5rem" }}>
          <h2>Generated Credentials</h2>
          <p className="subtitle">
            These credentials were <strong>not</strong> pushed to an Identity Hub. You will need to insert
            them manually. Copy the raw VC, or use the ready-to-run curl command (fill in your Identity Hub
            API key) to install each credential.
          </p>
          {generatedVcs.map((vc, i) => (
            <div key={`gen-${i}`} className="card" style={{ padding: "1rem", marginBottom: "1rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                <strong>{vc.credential_type ?? "Credential"}</strong>
                <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => copyToClipboard(vc.raw_vc, `gen-vc-${i}`)}
                  >
                    {copied === `gen-vc-${i}` ? "✓ Copied" : "Copy VC"}
                  </button>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => copyToClipboard(buildCurlForGenerated(vc), `gen-curl-${i}`)}
                  >
                    {copied === `gen-curl-${i}` ? "✓ Copied" : "Copy curl"}
                  </button>
                </div>
              </div>
              {vc.connector_did && (
                <code style={{ fontSize: "0.8em", wordBreak: "break-all", display: "block", marginTop: "8px" }}>
                  {vc.connector_did}
                </code>
              )}
            </div>
          ))}
        </div>
      )}

      <div style={{ marginTop: "2.5rem" }}>
        {authenticated ? (
          <DataTable
            title="Issued VCs"
            columns={vcColumns}
            rows={issuedVcs}
            keyFn={(vc) => vc.id}
            loading={vcsLoading}
            error={vcsError}
            emptyMessage="No VCs have been issued yet."
            onRefresh={fetchVcs}
          />
        ) : (
          <div className="card" style={{ padding: "1rem" }}>
            <h2>Issued VCs</h2>
            <p className="subtitle">Log in to view your previously issued credentials.</p>
          </div>
        )}
      </div>
    </div>
  );
}


