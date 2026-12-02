import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/authContext";
import { useConfig } from "../config/ConfigContext";
import { useProfile } from "../profile/profileContext";
import { FUNCTION_LABELS } from "./format";
import { MockToolbar } from "./MockToolbar";
import { navFor } from "./navigation";
import { Icon } from "./ui";

const navClass = ({ isActive }: { isActive: boolean }) => (isActive ? "nav-link active" : "nav-link");

const ROLE_TEXT = {
  applicant: "Applicant",
  participant: "Participant",
  community: "Community",
  issuer: "Issuer",
  governingAuthority: "Governing authority",
} as const;

export function Layout() {
  const { session, signIn, signOut } = useAuth();
  const { brand } = useConfig();
  const profile = useProfile();
  const [navOpen, setNavOpen] = useState(false);
  const shape = brand.logoShape ?? "wordmark";

  const roleText = session
    ? [...session.roles.map((r) => ROLE_TEXT[r]), ...session.functions.map((f) => FUNCTION_LABELS[f])].join(" · ")
    : "";

  return (
    <div className={`shell${navOpen ? " nav-open" : ""}`}>
      <header className="topbar">
        <button className="topbar-menu" aria-label="Menu" aria-expanded={navOpen} onClick={() => setNavOpen((v) => !v)}>
          <Icon name={navOpen ? "close" : "menu"} />
        </button>
        <NavLink to="/" className={`topbar-brand topbar-brand-${shape}`} onClick={() => setNavOpen(false)}>
          <img
            className="topbar-logo"
            src={brand.logo}
            alt={brand.name}
            onError={(e) => {
              (e.target as HTMLImageElement).style.display = "none";
            }}
          />
          {shape === "mark" && <span className="topbar-brand-name">{brand.name}</span>}
        </NavLink>
        <div className="topbar-title">
          <span className="topbar-portal">{brand.subtitle ?? "Data Space Portal"}</span>
          <span className="topbar-space">{profile.dataSpace.name}</span>
        </div>
        <div className="topbar-user">
          {session ? (
            <>
              <div className="topbar-user-text">
                <span className="topbar-user-name">{session.user.name}</span>
                <span className="topbar-user-roles">{roleText}</span>
              </div>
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
      </header>

      <MockToolbar />

      <div className="shell-body">
        <nav className="sidenav" aria-label="Main">
          {navFor(session, profile).map((section, i) => (
            <div key={section.title ?? i}>
              {section.title && <div className="nav-section">{section.title}</div>}
              {section.items.map((item) => (
                <NavLink key={item.to} to={item.to} end={item.end} className={navClass} onClick={() => setNavOpen(false)}>
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <main className="content">
          <div className="content-inner">
            <Outlet />
          </div>
          <footer className="site-footer">
            <div>
              <strong>{profile.dataSpace.name}</strong>
              <br />
              PCSS Trust Framework core {profile.coreVersion}, profile {profile.profileVersion}
            </div>
            <div className="site-footer-links">
              <Link to="/rules">Data space rules</Link>
              <Link to="/directory">Participant directory</Link>
              <Link to="/trusted-issuers">Trusted issuers</Link>
            </div>
          </footer>
        </main>
      </div>
    </div>
  );
}
