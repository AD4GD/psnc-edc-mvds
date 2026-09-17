import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

// Same external resources the connector dashboard links to, see
// src/data-dashboard/src/modules/edc-demo/components/introduction/introduction.component.ts
const ABOUT_URL = "https://www.greendealdata.eu/";
const WEBSITE_URL = ABOUT_URL;
const DOCUMENTATION_URL = "https://frameworks.greendealdata.eu";

interface Capability {
  icon: string;
  label: string;
  to: string;
  requiresAuth?: boolean;
}

interface Priority {
  icon: string;
  title: string;
  description: string;
  tone: "green" | "teal" | "lime" | "blue";
}

interface Step {
  title: string;
  description: string;
}

const PARTICIPANT_CAPABILITIES: Capability[] = [
  { icon: "how_to_reg", label: "Register your organisation as a participant", to: "/register" },
  { icon: "verified_user", label: "Track your onboarding and approval status", to: "/dashboard", requiresAuth: true },
  { icon: "badge", label: "Request verifiable credentials for your connectors", to: "/request-vc", requiresAuth: true },
  { icon: "manage_accounts", label: "Review your participant profile and identity", to: "/dashboard", requiresAuth: true },
];

const ADMIN_CAPABILITIES: Capability[] = [
  { icon: "assignment_turned_in", label: "Review and approve registration requests", to: "/admin/registrations" },
  { icon: "groups", label: "Manage onboarded participants", to: "/admin/participants" },
  { icon: "travel_explore", label: "Inspect the federated catalog", to: "/admin/federated-catalog" },
  { icon: "verified_user", label: "Check participant credentials and identities", to: "/dashboard" },
];

// The four Green Deal priorities shown on the connector dashboard landing page.
const PRIORITIES: Priority[] = [
  { icon: "eco", title: "Biodiversity", description: "Protecting and restoring nature and ecosystems.", tone: "green" },
  { icon: "public", title: "Climate Adaptation", description: "Building resilience to climate change impacts.", tone: "teal" },
  { icon: "autorenew", title: "Circular Economy", description: "Promoting resource efficiency and reuse.", tone: "lime" },
  { icon: "water_drop", title: "Zero Pollution", description: "Reducing pollution for a healthier environment.", tone: "blue" },
];

const STEPS: Step[] = [
  {
    title: "Register",
    description: "Submit your organisation's details and confirm your email address.",
  },
  {
    title: "Get onboarded",
    description: "A data space operator reviews your request and issues your participant identity.",
  },
  {
    title: "Connect",
    description: "Request credentials for your connector and start exchanging environmental data.",
  },
];

export function HomePage() {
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
                <span className="accent">SAGE</span> Data Space
              </>
            ) : (
              <>
                Join the <span className="accent">SAGE</span>
                <br />
                Data Space
              </>
            )}
          </h1>

          <p className="hero-lead">This portal is your gateway to the SAGE Green Deal Data Space.</p>
          <p className="hero-intro">
            SAGE — the Data Space for a Sustainable Green Europe — builds a federated, secure and
            interoperable ecosystem that enables environmental data sharing and reuse to accelerate
            the European Green Deal.
          </p>
          <p className="hero-body">
            Register your organisation, get onboarded as a participant, and manage the credentials
            your connectors need to exchange data securely under your own policies.
          </p>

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
            <a className="btn btn-ghost" href={ABOUT_URL} target="_blank" rel="noopener">
              <span className="material-icons">eco</span>
              About SAGE
            </a>
          </div>
        </div>

        <div className="hero-art" aria-hidden="true">
          <img src="/logo.png" alt="" />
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
              <a href={DOCUMENTATION_URL} target="_blank" rel="noopener">
                Read the documentation
              </a>{" "}
              or log in to pick up where you left off.
            </p>
          )}
        </section>

        <section className="panel">
          <h2>SAGE focuses on key Green Deal priorities</h2>
          <div className="priorities">
            {PRIORITIES.map((p) => (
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
          {STEPS.map((step, i) => (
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
          <div className="learn-title">Learn more about SAGE</div>
          <div className="learn-body">
            Visit the SAGE website for the latest news, resources and ways to get involved.
          </div>
        </div>
        <div className="learn-actions">
          <a className="btn btn-ghost" href={DOCUMENTATION_URL} target="_blank" rel="noopener">
            <span className="material-icons">menu_book</span>
            Documentation
          </a>
          <a className="btn btn-ghost" href={WEBSITE_URL} target="_blank" rel="noopener">
            <span className="material-icons">open_in_new</span>
            greendealdata.eu
          </a>
        </div>
      </section>

      <footer className="landing-footer">
        <img className="footer-mark" src="/logo.png" alt="" />
        <div className="footer-text">
          <div className="footer-title">SAGE — The Data Space for a Sustainable Green Europe</div>
          <div className="footer-body">
            Building a trusted, federated and interoperable Green Deal Data Space for secure
            environmental data sharing across Europe.
          </div>
        </div>
        <a className="footer-link" href={WEBSITE_URL} target="_blank" rel="noopener">
          <span className="material-icons">public</span>
          www.greendealdata.eu
        </a>
      </footer>
    </div>
  );
}
