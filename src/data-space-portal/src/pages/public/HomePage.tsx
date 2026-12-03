import { useEffect, useState, type MouseEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import { useAuth } from "../../auth/authContext";
import { ONBOARDING_STEPS, formatDate } from "../../components/format";
import { landingFor } from "../../components/navigation";
import { Card, Figures, Mono, Notice } from "../../components/ui";
import { useConfig } from "../../config/ConfigContext";
import { fillPlaceholders, sanitizeLandingHtml } from "../../config/landingHtml";
import { useProfile } from "../../profile/profileContext";

const MORE = "<!-- more -->";

/** The brand's landing HTML, split at `<!-- more -->` into the masthead and the part below it. */
function useLandingHtml(url: string | undefined, signedIn: boolean): [string, string] | null {
  const profile = useProfile();
  const [loaded, setLoaded] = useState<{ url: string; html: string | null } | null>(null);

  useEffect(() => {
    if (!url) return;
    let cancelled = false;
    fetch(url, { cache: "no-store" })
      .then((res) => (res.ok && res.headers.get("content-type")?.includes("text/html") ? res.text() : null))
      .then(
        (html) => !cancelled && setLoaded({ url, html }),
        () => !cancelled && setLoaded({ url, html: null }),
      );
    return () => {
      cancelled = true;
    };
  }, [url]);

  if (!url || loaded?.url !== url || !loaded.html) return null;
  const filled = fillPlaceholders(loaded.html, {
    dataSpaceName: profile.dataSpace.name,
    dataSpaceId: profile.dataSpace.id,
    profileVersion: profile.profileVersion,
  });
  const [top, ...rest] = filled.split(MORE);
  return [sanitizeLandingHtml(top, { signedIn }), sanitizeLandingHtml(rest.join(""), { signedIn })];
}

function Html({ html }: { html: string }) {
  const navigate = useNavigate();
  const followInternalLinks = (e: MouseEvent<HTMLDivElement>) => {
    const link = (e.target as HTMLElement).closest("a");
    const href = link?.getAttribute("href");
    if (link && href?.startsWith("/") && !link.target && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      navigate(href);
    }
  };
  return <div className="landing-html" onClick={followInternalLinks} dangerouslySetInnerHTML={{ __html: html }} />;
}

function DataSpaceFigures() {
  const profile = useProfile();
  const directory = useQuery((hub) => hub.listDirectory(), []);
  const issuers = useQuery((hub) => hub.getTrustedIssuerList(), []);
  const entries = directory.data?.items ?? [];
  const loading = "…";
  return (
    <Figures
      items={[
        { label: "participants", icon: "apartment", value: directory.data ? directory.data.total : loading, to: "/directory" },
        { label: "countries", icon: "language", value: directory.data ? new Set(entries.map((e) => e.country)).size : loading },
        profile.naturalPersons.admitted
          ? {
              label: "farmers and other natural persons",
              icon: "person",
              value: directory.data ? entries.filter((e) => e.entityType === "naturalPerson").length : loading,
            }
          : { label: "communities", icon: "groups", value: directory.data ? entries.filter((e) => e.roles.includes("communityRegistration")).length : loading },
        { label: "trusted issuers", icon: "verified_user", value: issuers.data ? issuers.data.issuers.length : loading, to: "/trusted-issuers" },
      ]}
    />
  );
}

function Operators() {
  const operators = useQuery((hub) => hub.listOperators(), []);
  if (!operators.data?.length) return null;
  return (
    <Card title="Operators of the shared services">
      <table className="ptf-table">
        <thead>
          <tr>
            <th>Service</th>
            <th>Operator</th>
            <th>DID</th>
            <th>Since</th>
          </tr>
        </thead>
        <tbody>
          {operators.data.map((o) => (
            <tr key={o.service + o.did}>
              <td>{o.service}</td>
              <td>{o.operator}</td>
              <td>
                <Mono>{o.did}</Mono>
              </td>
              <td>{formatDate(o.since)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function AdmissionProcedure() {
  const profile = useProfile();
  return (
    <Card title="Admission procedure">
      <ol className="ptf-track">
        {ONBOARDING_STEPS.map((s, i) => (
          <li key={s.stage}>
            <span className="ptf-track-number">{i + 1}</span>
            <span className="ptf-track-title">{s.title}</span>
            <span className="ptf-track-detail">{s.detail}</span>
          </li>
        ))}
      </ol>
      {profile.communityRegistration.enabled && (
        <p style={{ marginTop: 16 }}>
          Members of a community appointed to register them, such as a data sharing initiative, join through the platform of their community and do not
          apply here.
          {profile.naturalPersons.admitted && profile.naturalPersons.onlyThroughCommunity && ` ${profile.naturalPersons.description} They are admitted only in this way.`}
        </p>
      )}
    </Card>
  );
}

export function HomePage() {
  const { brand } = useConfig();
  const { session } = useAuth();
  const profile = useProfile();
  const landing = useLandingHtml(brand.landingHtml, Boolean(session));
  const [failedLogo, setFailedLogo] = useState<string | null>(null);
  const logo = brand.dataSpaceLogo !== failedLogo ? brand.dataSpaceLogo : undefined;

  return (
    <div className="page ptf-wide">
      <section className="masthead">
        <div className="masthead-grid">
          <div className={logo ? "masthead-intro has-logo" : "masthead-intro"}>
            {logo && <img className="masthead-logo" src={logo} alt="" onError={() => setFailedLogo(logo)} />}
            {landing ? (
              <Html html={landing[0]} />
            ) : (
              <div className="landing-html">
                <h1 className="lp-title">{profile.dataSpace.name}</h1>
              </div>
            )}
          </div>
          <DataSpaceFigures />
        </div>
      </section>

      {session && (
        <Notice>
          Signed in as {session.user.name}. <Link to={landingFor(session)}>Continue to your pages</Link>
        </Notice>
      )}

      {landing?.[1] && <Html html={landing[1]} />}

      {!session && <AdmissionProcedure />}

      <Operators />
    </div>
  );
}
