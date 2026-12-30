import { useState } from "react";
import type { Action } from "../api/apiContext";
import { useHub } from "../api/apiContext";
import type { Credential } from "../api/types";
import { ErrorText, KeyValues, Modal, RequiredMark } from "./ui";
import { formatDate } from "./format";

export function RenewDialog({ credential, action, onClose }: { credential: Credential; action: Action; onClose: () => void }) {
  const hub = useHub();
  const [consulted, setConsulted] = useState(false);
  const close = () => {
    action.clearError();
    onClose();
  };

  return (
    <Modal
      title={`Renew the ${credential.type} of ${credential.holderName}`}
      onClose={close}
      actions={
        <>
          <button className="btn btn-secondary" disabled={action.busy} onClick={close}>
            Cancel
          </button>
          <button
            className="btn btn-approve"
            disabled={action.busy || !consulted}
            onClick={async () => {
              if (await action.run(() => hub.renewCredential(credential.id, { registerConsulted: true }))) onClose();
            }}
          >
            {action.busy ? "Testing…" : "Test and renew"}
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">The hub repeats the conformance test of the holder's connector and then issues the new credential.</p>
      <KeyValues
        rows={[
          ["Holder", credential.holderName],
          ["Expires", formatDate(credential.validUntil)],
        ]}
      />
      <label className="ptf-check">
        <input type="checkbox" aria-required checked={consulted} onChange={(e) => setConsulted(e.target.checked)} />
        <span>
          I consulted the register. It still lists the organisation with the same name, identifier and country.
          <RequiredMark />
        </span>
      </label>
      <ErrorText error={action.error} />
    </Modal>
  );
}
