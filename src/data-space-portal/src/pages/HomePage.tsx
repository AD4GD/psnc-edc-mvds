import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { CeadsNetworkArt } from "../components/CeadsNetworkArt";

const ABOUT_URL = "https://ceads.eu";
const WEBSITE_URL = "https://ceads.eu";
const DOCUMENTATION_URL = "https://ceads.eu/how-ceads-works";
const ONBOARDING_URL = "https://ceads.eu/call";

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
  tone: "green" | "teal" | "blue";
}

interface Step {
  title: string;
  description: string;
}

const PARTICIPANT_CAPABILITIES: Capability[] = [
  { icon: "how_to_reg", label: "Register your organisation as a participant", to: "/register" },
  { icon: "verified_user", label: "Track your onboarding and approval status", to: "/dashboard", requiresAuth: true },
  { icon: "hub", label: "Register and manage the connectors you operate", to: "/connectors", requiresAuth: true },
  { icon: "badge", label: "Request verifiable credentials for your connectors", to: "/request-vc", requiresAuth: true },
];

const ADMIN_CAPABILITIES: Capability[] = [
  { icon: "assignment_turned_in", label: "Review and approve registration requests", to: "/admin/registrations" },
  { icon: "groups", label: "Manage onboarded participants", to: "/admin/participants" },
  { icon: "travel_explore", label: "Inspect the federated catalog", to: "/admin/federated-catalog" },
  { icon: "verified_user", label: "Check participant credentials and connectors", to: "/dashboard" },
];

const PRIORITIES: Priority[] = [
  { icon: "eco", title: "Sustainability", description: "Promoting sustainable farming and efficient resource use.", tone: "green" },
  { icon: "auto_graph", title: "Innovation", description: "Enabling data-driven innovation and new business opportunities.", tone: "green" },
  { icon: "verified_user", title: "Data Sovereignty", description: "Keeping control of data with clear policies and trusted exchange.", tone: "teal" },
  { icon: "groups", title: "Collaboration", description: "Bringing together stakeholders across the agri-food value chain.", tone: "blue" },
  { icon: "public", title: "Interoperability", description: "Ensuring data can be easily discovered, combined and reused.", tone: "blue" },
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
    description: "Register your connector, request its credentials, and start exchanging data.",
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
                <span className="accent">CEADS</span> Data Space
              </>
            ) : (
              <>
                Join the <span className="accent">CEADS</span>
                <br />
                Data Space
              </>
            )}
          </h1>

          <p className="hero-intro">
            CEADS (Common European Agricultural Data Space) enables trusted access, sharing and
            reuse of agricultural data across Europe to support innovation, sustainability and
            food security.
          </p>
          <p className="hero-body">
            This portal is the front door to the data space: register your organisation, get
            onboarded as a participant, and manage the connectors and credentials you need to
            exchange data under your own policies.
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
              <span className="material-icons">open_in_new</span>
              About CEADS
            </a>
          </div>
        </div>

        <CeadsNetworkArt />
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
              Already a participant? <a href={ONBOARDING_URL} target="_blank" rel="noopener">Read the onboarding guide</a> or
              log in to pick up where you left off.
            </p>
          )}
        </section>

        <section className="panel">
          <h2>CEADS supports key priorities</h2>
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
          <div className="learn-title">Learn more about CEADS</div>
          <div className="learn-body">
            Visit the CEADS website for news, resources and ways to get involved.
          </div>
        </div>
        <div className="learn-actions">
          <a className="btn btn-ghost" href={DOCUMENTATION_URL} target="_blank" rel="noopener">
            <span className="material-icons">menu_book</span>
            Documentation
          </a>
          <a className="btn btn-ghost" href={WEBSITE_URL} target="_blank" rel="noopener">
            <span className="material-icons">open_in_new</span>
            Visit ceads.eu
          </a>
        </div>
      </section>

      <footer className="landing-footer">
        <img className="footer-mark" src="/logo.png" alt="" />
        <div className="footer-text">
          <div className="footer-title">CEADS — Common European Agricultural Data Space</div>
          <div className="footer-body">
            Building a trusted, interoperable and secure data space for agriculture and rural
            communities across Europe.
          </div>
        </div>
        <a className="footer-link" href={WEBSITE_URL} target="_blank" rel="noopener">
          <span className="material-icons">public</span>
          ceads.eu
        </a>
      </footer>
    </div>
  );
}
