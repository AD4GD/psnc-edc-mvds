import type { ReactNode } from "react";
import { useAuth } from "../../auth/authContext";
import { catalogueOpenTo } from "../../components/navigation";
import { Loading, Notice, PageHeader } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

/** Shows the catalogue pages only where the profile operates a catalogue service and opens it to the viewer. */
export function CatalogueGate({ children }: { children: ReactNode }) {
  const { ready, session, signIn } = useAuth();
  const profile = useProfile();
  if (!ready) return <Loading />;
  if (catalogueOpenTo(session, profile)) return <>{children}</>;
  return (
    <div className="page">
      <PageHeader title="Catalogue" />
      {profile.catalogue.enabled ? (
        <Notice title="Sign in required">
          <p>The catalogue of {profile.dataSpace.name} is available after signing in.</p>
          <button className="btn btn-primary" onClick={signIn}>
            Sign in
          </button>
        </Notice>
      ) : (
        <Notice>This data space operates no catalogue service.</Notice>
      )}
    </div>
  );
}
