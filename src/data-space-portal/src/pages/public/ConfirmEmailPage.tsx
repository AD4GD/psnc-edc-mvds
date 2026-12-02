import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { errorMessage, useHub } from "../../api/apiContext";
import { useAuth, useMock } from "../../auth/authContext";
import { Card, Loading, Notice, PageHeader } from "../../components/ui";

type Result = { token: string; ok: true; reference: string } | { token: string; ok: false; error: string };

/** The link in the confirmation email. `/email-confirmed?status=` is kept for links the hub sent before. */
export function ConfirmEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const legacyStatus = params.get("status");
  const hub = useHub();
  const { signIn } = useAuth();
  const mock = useMock();
  const [result, setResult] = useState<Result | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    hub.confirmEmail(token).then(
      (r) => !cancelled && setResult({ token, ok: true, reference: r.reference }),
      (err) => !cancelled && setResult({ token, ok: false, error: errorMessage(err) }),
    );
    return () => {
      cancelled = true;
    };
  }, [hub, token]);

  if (!token) {
    return (
      <div className="page">
        <PageHeader title="Email confirmation" />
        {legacyStatus === "error" ? (
          <Notice tone="danger">The confirmation link is invalid or has expired. Apply again or contact the support of the data space.</Notice>
        ) : legacyStatus ? (
          <Notice tone="success">Your email address is confirmed. Sign in to continue with your application.</Notice>
        ) : (
          <Notice tone="warning">The link has no confirmation token.</Notice>
        )}
      </div>
    );
  }

  const current = result?.token === token ? result : null;
  if (!current) return <Loading label="Confirming your email address…" />;

  return (
    <div className="page">
      <PageHeader title="Email confirmation" section="3.2" />
      {current.ok ? (
        <Card tone="success" title="Email address confirmed">
          <p>
            The email address of application {current.reference} is confirmed and your account has been created. Sign in to accept the accession agreement
            and follow the review.
          </p>
          {mock ? (
            <Notice tone="warning" title="Mock data">
              Choose the applicant in the <strong>Acting as</strong> list at the top, or <Link to="/sign-in">open the sign-in page</Link>.
            </Notice>
          ) : (
            <button className="btn btn-primary" onClick={signIn}>
              Sign in
            </button>
          )}
        </Card>
      ) : (
        <Notice tone="danger">{current.error}</Notice>
      )}
    </div>
  );
}
