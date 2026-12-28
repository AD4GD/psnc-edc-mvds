import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import type { BrandConfig, BrandLanding } from "../config/brand";

interface Capability {
  icon: string;
  label: string;
  to: string;
  requiresAuth?: boolean;
}

const PARTICIPANT_CAPABILITIES: Capability[] = [
  { icon: "how_to_reg", label: "Register your organisation as a participant", to: "/register" },
  { icon: "verified_user", label: "Track your onboarding and approval status", to: "/dashboard", requiresAuth: true },
  { icon: "hub", label: "Register and manage the connectors you operate", to: "/connectors", requiresAuth: true },
  { icon: "badge", label: "Request verifiable credentials for your connectors", to: "/connectors", requiresAuth: true },
  { icon: "manage_accounts", label: "Review your participant profile and identity", to: "/dashboard", requiresAuth: true },
];

const ADMIN_CAPABILITIES: Capability[] = [
  { icon: "assignment_turned_in", label: "Review and approve registration requests", to: "/admin/registrations" },
  { icon: "groups", label: "Manage onboarded participants", to: "/admin/participants" },
  { icon: "travel_explore", label: "Inspect the federated catalog", to: "/admin/federated-catalog" },
  { icon: "policy", label: "Set the data space's credentials and trusted issuers", to: "/admin/dataspace" },
  { icon: "verified_user", label: "Check participant credentials and identities", to: "/dashboard" },
];

export function BrandHome({ brand, landing }: { brand: BrandConfig; landing: BrandLanding }) {
  const { authenticated, user, login } = useAuth();
  const navigate = useNavigate();
  const isAdmin = Boolean(user?.is_admin);
  const capabilities = isAdmin ? ADMIN_CAPABILITIES : PARTICIPANT_CAPABILITIES;

  const openCapability = (cap: Capability) => {
    if (cap.requiresAuth && !authenticated) {
      login();
      return;
    }
    navigate(cap.to);
  };

  return (
    <div className="landing">
      <section className="hero">
        <div className="hero-content">
          <h1>
            {authenticated ? (
              <>
                Welcome back to the
                <br />
                <span className="accent">{landing.headingAccent}</span> Data Space
              </>
            ) : (
              <>
                Join the <span className="accent">{landing.headingAccent}</span>
                <br />
                Data Space
              </>
            )}
          </h1>

          {landing.lead && <p className="hero-lead">{landing.lead}</p>}
          <p className="hero-intro">{landing.intro}</p>
          <p className="hero-body">{landing.body}</p>

          <div className="hero-actions">
            {authenticated ? (
              <button className="btn btn-primary" onClick={() => navigate("/dashboard")}>
                <span className="material-icons">dashboard</span>
                Go to dashboard
              </button>
            ) : (
              <>
                <button className="btn btn-primary" onClick={() => navigate("/register")}>
                  <span className="material-icons">how_to_reg</span>
                  Register your organisation
                </button>
                <button className="btn btn-ghost" onClick={login}>
                  <span className="material-icons">login</span>
                  Log in
                </button>
              </>
            )}
            <a className="btn btn-ghost" href={landing.links.about.url} target="_blank" rel="noopener">
              <span className="material-icons">{landing.links.about.icon ?? "open_in_new"}</span>
              {landing.links.about.label}
            </a>
          </div>
        </div>

        <div className="hero-art" aria-hidden="true">
          <img src={landing.heroImage} alt="" />
        </div>
      </section>

      <div className="columns">
        <section className="panel">
          <h2>{isAdmin ? "What you can do as an operator" : "What you can do in this portal"}</h2>
          {capabilities.map((cap) => (
            <button key={cap.to + cap.label} className="capability" onClick={() => openCapability(cap)}>
              <span className="material-icons">{cap.icon}</span>
              <span>{cap.label}</span>
              <span className="material-icons chevron">chevron_right</span>
            </button>
          ))}
          {!authenticated && (
            <p className="panel-note">
              Already a participant?{" "}
              <a href={landing.links.documentation.url} target="_blank" rel="noopener">
                Read the documentation
              </a>{" "}
              or log in to pick up where you left off.
            </p>
          )}
        </section>

        <section className="panel">
          <h2>{landing.prioritiesTitle}</h2>
          <div className="priorities" style={{ ["--priority-cols" as string]: landing.priorityColumns ?? 2 }}>
            {landing.priorities.map((p) => (
              <div className="priority" key={p.title}>
                <div className={`priority-icon tone-${p.tone}`}>
                  <span className="material-icons">{p.icon}</span>
                </div>
                <div className={`priority-title tone-${p.tone}`}>{p.title}</div>
                <div className="priority-desc">{p.description}</div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {!isAdmin && (
        <section className="steps">
          {landing.steps.map((step, i) => (
            <div className="step" key={step.title}>
              <div className="step-num">{i + 1}</div>
              <div className="step-title">{step.title}</div>
              <div className="step-body">{step.description}</div>
            </div>
          ))}
        </section>
      )}

      <section className="learn-more">
        <div className="learn-icon">
          <span className="material-icons">public</span>
        </div>
        <div className="learn-text">
          <div className="learn-title">{landing.learnMore.title}</div>
          <div className="learn-body">{landing.learnMore.body}</div>
        </div>
        <div className="learn-actions">
          <a className="btn btn-ghost" href={landing.links.documentation.url} target="_blank" rel="noopener">
            <span className="material-icons">{landing.links.documentation.icon ?? "menu_book"}</span>
            {landing.links.documentation.label}
          </a>
          <a className="btn btn-ghost" href={landing.links.website.url} target="_blank" rel="noopener">
            <span className="material-icons">{landing.links.website.icon ?? "open_in_new"}</span>
            {landing.links.website.label}
          </a>
        </div>
      </section>

      <footer className="landing-footer">
        <img className="footer-mark" src={brand.logo} alt="" />
        <div className="footer-text">
          <div className="footer-title">{landing.footer.title}</div>
          <div className="footer-body">{landing.footer.body}</div>
        </div>
        <a className="footer-link" href={landing.links.website.url} target="_blank" rel="noopener">
          <span className="material-icons">public</span>
          {new URL(landing.links.website.url).host}
        </a>
      </footer>
    </div>
  );
}
