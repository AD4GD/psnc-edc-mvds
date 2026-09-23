import { useRef, useState } from "react";
import type { IShareIdentityInput } from "../api/apiClient";

/**
 * Collects the participant's iSHARE party id and the CA-issued material behind it, for
 * registering in the virtual connector and for rotating the certificate later. It holds
 * its own draft and reports the finished identity, or null while something is missing.
 */
interface Draft {
  clientId: string;
  /** Most iSHARE CAs hand out a .p12, so that is the default. */
  mode: "pkcs12" | "pem";
  pkcs12Base64: string;
  pkcs12FileName: string;
  pkcs12Password: string;
  certificateChainPem: string;
  certificateFileName: string;
  privateKeyPem: string;
  privateKeyFileName: string;
  privateKeyPassword: string;
}

function emptyDraft(clientId: string): Draft {
  return {
    clientId,
    mode: "pkcs12",
    pkcs12Base64: "",
    pkcs12FileName: "",
    pkcs12Password: "",
    certificateChainPem: "",
    certificateFileName: "",
    privateKeyPem: "",
    privateKeyFileName: "",
    privateKeyPassword: "",
  };
}

function toInput(draft: Draft): IShareIdentityInput | null {
  // The party id is optional here: the hub reads it from the certificate's subject
  // serialNumber, and only checks it against this field when it is filled in.
  const clientId = draft.clientId.trim() || undefined;
  if (draft.mode === "pkcs12") {
    if (!draft.pkcs12Base64) return null;
    return {
      client_id: clientId,
      pkcs12_base64: draft.pkcs12Base64,
      pkcs12_password: draft.pkcs12Password || undefined,
    };
  }
  if (!draft.certificateChainPem || !draft.privateKeyPem) return null;
  return {
    client_id: clientId,
    certificate_chain_pem: draft.certificateChainPem,
    private_key_pem: draft.privateKeyPem,
    private_key_password: draft.privateKeyPassword || undefined,
  };
}

async function readAsBase64(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  // Chunked: spreading a whole bundle into String.fromCharCode blows the argument limit.
  for (let i = 0; i < bytes.length; i += 8192) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  return btoa(binary);
}

function FilePicker({
  label,
  accept,
  fileName,
  onFile,
}: {
  label: string;
  accept: string;
  fileName: string;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
      <button type="button" className="btn btn-secondary btn-sm" onClick={() => input.current?.click()}>
        {label}
      </button>
      <span className="text-muted" style={{ fontSize: "12px", wordBreak: "break-all" }}>
        {fileName || "no file chosen yet"}
      </span>
      <input
        ref={input}
        type="file"
        accept={accept}
        style={{ display: "none" }}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
          // Let the same file be picked again after a rejected upload.
          e.target.value = "";
        }}
      />
    </div>
  );
}

export function IShareIdentityForm({
  initialClientId = "",
  onChange,
}: {
  /** Pre-filled when rotating: the certificate changes, the party id does not. */
  initialClientId?: string;
  onChange: (identity: IShareIdentityInput | null) => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => emptyDraft(initialClientId));
  // Reading a file is async, so a patch can land on a closure older than the current
  // draft - the ref, not the closure, is what the next patch builds on.
  const latest = useRef(draft);

  const patch = (fields: Partial<Draft>) => {
    const next = { ...latest.current, ...fields };
    latest.current = next;
    setDraft(next);
    onChange(toInput(next));
  };

  return (
    <>
      <div className="form-field">
        <label>Signing material *</label>
        <div style={{ display: "flex", gap: "16px", flexWrap: "wrap", marginBottom: "8px" }}>
          {(["pkcs12", "pem"] as const).map((mode) => (
            <label key={mode} style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
              <input
                type="radio"
                name="ishare-material-mode"
                checked={draft.mode === mode}
                onChange={() => patch({ mode })}
              />
              {mode === "pkcs12" ? "PKCS#12 bundle (.p12 / .pfx)" : "Certificate + key (PEM)"}
            </label>
          ))}
        </div>

        {draft.mode === "pkcs12" ? (
          <>
            <FilePicker
              label="Choose .p12 / .pfx"
              accept=".p12,.pfx,application/x-pkcs12"
              fileName={draft.pkcs12FileName}
              onFile={async (file) =>
                patch({ pkcs12Base64: await readAsBase64(file), pkcs12FileName: file.name })
              }
            />
            <input
              type="password"
              autoComplete="new-password"
              value={draft.pkcs12Password}
              onChange={(e) => patch({ pkcs12Password: e.target.value })}
              placeholder="bundle password (if any)"
              style={{ marginTop: "8px" }}
            />
          </>
        ) : (
          <>
            <small className="text-muted" style={{ fontSize: "12px", display: "block", marginBottom: "8px" }}>
              Two files, both PEM: the certificate chain and the private key it was issued for.
            </small>
            <FilePicker
              label="Certificate chain (.pem)"
              accept=".pem,.crt,.cer,.chain"
              fileName={draft.certificateFileName}
              onFile={async (file) =>
                patch({ certificateChainPem: await file.text(), certificateFileName: file.name })
              }
            />
            <div style={{ marginTop: "8px" }}>
              <FilePicker
                label="Private key (.pem)"
                accept=".pem,.key"
                fileName={draft.privateKeyFileName}
                onFile={async (file) =>
                  patch({ privateKeyPem: await file.text(), privateKeyFileName: file.name })
                }
              />
            </div>
            <input
              type="password"
              autoComplete="new-password"
              value={draft.privateKeyPassword}
              onChange={(e) => patch({ privateKeyPassword: e.target.value })}
              placeholder="key passphrase (if encrypted)"
              style={{ marginTop: "8px" }}
            />
          </>
        )}
        <small className="text-muted" style={{ fontSize: "12px" }}>
          {draft.mode === "pem" && (
            <>
              The chain file starts with <code>-----BEGIN CERTIFICATE-----</code>, the key file with{" "}
              <code>-----BEGIN PRIVATE KEY-----</code>.{" "}
            </>
          )}
          The private key is forwarded to the virtual connector's vault and is never stored by the
          portal. Your iSHARE party id is read from the certificate.
        </small>
      </div>

      <details>
        <summary className="text-muted" style={{ fontSize: "12px", cursor: "pointer" }}>
          My certificate has no party id in it
        </summary>
        <div className="form-field" style={{ marginTop: "8px" }}>
          <label>iSHARE party id (EORI)</label>
          <input
            value={draft.clientId}
            onChange={(e) => patch({ clientId: e.target.value })}
            placeholder="e.g. EU.EORI.PL0000000002"
            maxLength={128}
          />
          <small className="text-muted" style={{ fontSize: "12px" }}>
            Normally left empty. Filled in, it is checked against the certificate's subject
            serialNumber - the same comparison the Participant Registry makes.
          </small>
        </div>
      </details>
    </>
  );
}
