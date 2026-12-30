import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { useQuery } from "../api/apiContext";
import { useAuth } from "../auth/authContext";
import { useConfig } from "../config/ConfigContext";
import { useProfile } from "../profile/profileContext";
import { FUNCTION_LABELS } from "./format";
import { MockToolbar } from "./MockToolbar";
import { catalogueOpenTo, navFor, type NavItem } from "./navigation";
import { Icon } from "./ui";

const ROLE_TEXT = {
  applicant: "Applicant",
  participant: "Participant",
  community: "Community",
  issuer: "Issuer",
  governingAuthority: "Governing authority",
} as const;

function Footer() {
  const { session } = useAuth();
  const profile = useProfile();
  const operators = useQuery((hub) => hub.listOperators(), []);
  const portal = operators.data?.find((o) => o.service.toLowerCase().includes("portal"));
  const issuers = (operators.data ?? []).filter((o) => o.role === "issuer");
  const catalogue = profile.catalogue.enabled ? operators.data?.find((o) => o.service.toLowerCase().includes("catalogue")) : undefined;

  return (
    <footer className="site-footer">
      <div className="site-footer-columns site-container">
        <div>
          <h2 className="label-caps">{profile.dataSpace.name}</h2>
          <p>
            Profile {profile.dataSpace.id} {profile.profileVersion} of the PCSS Trust Framework core {profile.coreVersion}.
          </p>
        </div>
        <div>
          <h2 className="label-caps">The data space</h2>
          <ul>
            <li>
              <Link to="/rules">Data space rules</Link>
            </li>
            <li>
              <Link to="/directory">Participant directory</Link>
            </li>
            {catalogueOpenTo(session, profile) && (
              <li>
                <Link to="/catalogue">Catalogue</Link>
              </li>
            )}
            <li>
              <Link to="/trusted-issuers">Trusted issuers</Link>
            </li>
            {!session && (
              <li>
                <Link to="/apply">Apply to join</Link>
              </li>
            )}
          </ul>
        </div>
        <div>
          <h2 className="label-caps">Operators</h2>
          <ul>
            {portal && <li>Portal: {portal.operator}</li>}
            {issuers.map((o) => (
              <li key={o.did}>Issuer: {o.operator}</li>
            ))}
            {catalogue && <li>Catalogue: {catalogue.operator}</li>}
          </ul>
        </div>
      </div>
      <div className="site-footer-bottom">
        <div className="site-container">Data Space Portal, the reference implementation of the PCSS Trust Framework</div>
      </div>
    </footer>
  );
}

function NavLinks({ items, onNavigate }: { items: NavItem[]; onNavigate: () => void }) {
  return items.map((item) => (
    <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => (isActive ? "nav-link active" : "nav-link")} onClick={onNavigate}>
      <Icon name={item.icon} />
      <span>{item.label}</span>
    </NavLink>
  ));
}

export function Layout() {
  const { session, signIn, signOut } = useAuth();
  const { brand } = useConfig();
  const profile = useProfile();
  const [navOpen, setNavOpen] = useState(false);
  const closeNav = () => setNavOpen(false);
  const shape = brand.logoShape ?? "wordmark";
  const sections = navFor(session, profile);

  const roleText = session
    ? [...session.roles.map((r) => ROLE_TEXT[r]), ...session.functions.map((f) => FUNCTION_LABELS[f])].join(" · ")
    : "";

  return (
    <div className={navOpen ? "shell nav-open" : "shell"}>
      <header className="site-header">
        <div className="topbar">
          <div className="site-container">
            <button className="topbar-menu" aria-label="Menu" aria-expanded={navOpen} onClick={() => setNavOpen((v) => !v)}>
              <Icon name={navOpen ? "close" : "menu"} />
            </button>
            <Link to="/" className="topbar-brand" onClick={closeNav}>
              <img
                className="topbar-logo"
                src={brand.logo}
                alt={brand.name}
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
              {shape === "mark" && <span className="topbar-brand-name">{brand.name}</span>}
            </Link>
            <Link to="/" className="topbar-title" onClick={closeNav}>
              <span className="topbar-portal">{brand.subtitle ?? "Data Space Portal"}</span>
              <span className="topbar-space">{profile.dataSpace.name}</span>
            </Link>
            <div className="topbar-user">
              {session ? (
                <>
                  <span className="topbar-user-text">
                    <span className="topbar-user-name">{session.user.name}</span>
                    <span className="topbar-user-roles">{roleText}</span>
                  </span>
                  <button className="btn btn-secondary btn-sm" onClick={signOut}>
                    Sign out
                  </button>
                </>
              ) : (
                <button className="btn btn-primary btn-sm" onClick={signIn}>
                  Sign in
                </button>
              )}
            </div>
          </div>
        </div>
      </header>

      <MockToolbar />

      <div className="shell-body">
        <nav className="sidenav" aria-label="Main">
          {sections.map((section) => (
            <div key={section.title}>
              <div className="nav-section label-caps">{section.title}</div>
              <NavLinks items={section.items} onNavigate={closeNav} />
            </div>
          ))}
        </nav>

        <main className="content">
          <div className="content-inner site-container">
            <Outlet />
          </div>
          <Footer />
        </main>
      </div>
    </div>
  );
}
