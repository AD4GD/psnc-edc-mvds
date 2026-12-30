import { useAction, useHub } from "../api/apiContext";
import { ErrorText } from "./ui";

/** Downloads the signed agreement that the applicant uploaded. */
export function SignedCopyButton({ applicationId, fileName }: { applicationId: string; fileName: string }) {
  const hub = useHub();
  const action = useAction();

  const download = () =>
    action.run(async () => {
      const url = URL.createObjectURL(await hub.getSignedCopy(applicationId));
      const link = document.createElement("a");
      link.href = url;
      link.download = fileName;
      link.click();
      URL.revokeObjectURL(url);
    });

  return (
    <>
      <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={download}>
        Download {fileName}
      </button>
      <ErrorText error={action.error} />
    </>
  );
}
