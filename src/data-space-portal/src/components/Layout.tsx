import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useConfig } from "../config/ConfigContext";

const navClass = ({ isActive }: { isActive: boolean }) => (isActive ? "nav-link active" : "nav-link");

// Menu icons come with a brand; the stock portal shows text only.
function NavIcon({ name }: { name: string }) {
  return useConfig().brand ? <span className="material-icons">{name}</span> : null;
}

export function Layout() {
  const { authenticated, user, login, logout } = useAuth();
  const { brand } = useConfig();

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          {brand ? (
            <NavLink to="/" className={`brand${brand.logoShape === "wordmark" ? " brand-wordmark" : ""}`}>
              <img
                className="brand-mark"
                src={brand.logo}
                alt={brand.name}
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = "none";
                }}
              />
              {brand.logoShape !== "wordmark" && (
                <span className="brand-text">
                  <span className="brand-name">{brand.name}</span>
                  {brand.subtitle && <span className="brand-sub">{brand.subtitle}</span>}
                </span>
              )}
            </NavLink>
          ) : (
            <>
              <img
                src="/logo.png"
                alt="Logo"
                style={{ height: 32, marginBottom: 8, display: "block" }}
                onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
              />
              <h2>Data Space</h2>
              <span className="sidebar-subtitle">Portal</span>
            </>
          )}
        </div>

        <nav className="sidebar-nav">
          <NavLink to="/" className={navClass} end>
            <NavIcon name="home" />
            Home
          </NavLink>

          {!authenticated && (
            <>
              <NavLink to="/register" className={navClass}>
                <NavIcon name="how_to_reg" />
                Register
              </NavLink>
              <button className="nav-link nav-btn" onClick={login}>
                <NavIcon name="login" />
                Login
              </button>
            </>
          )}

          {authenticated && (
            <>
              {!user?.is_admin && (
                <>
                  <div className="nav-section">Participant</div>
                  <NavLink to="/dashboard" className={navClass}>
                    <NavIcon name="dashboard" />
                    Overview
                  </NavLink>
                  <NavLink to="/connectors" className={navClass}>
                    <NavIcon name="hub" />
                    Connectors
                  </NavLink>
                  {user?.onboarding_mode !== "ishare" && (
                    <NavLink to="/request-vc" className={navClass}>
                      <NavIcon name="badge" />
                      Verifiable Credentials
                    </NavLink>
                  )}
                </>
              )}

              {user?.is_admin && (
                <>
                  <NavLink to="/dashboard" className={navClass}>
                    <NavIcon name="dashboard" />
                    Dashboard
                  </NavLink>
                  <div className="nav-section">Admin</div>
                  <NavLink to="/admin/registrations" className={navClass}>
                    <NavIcon name="assignment_turned_in" />
                    Registrations
                  </NavLink>
                  <NavLink to="/admin/participants" className={navClass}>
                    <NavIcon name="groups" />
                    Participants
                  </NavLink>
                  <NavLink to="/admin/federated-catalog" className={navClass}>
                    <NavIcon name="travel_explore" />
                    Federated Catalog
                  </NavLink>
                </>
              )}
            </>
          )}
        </nav>

        {authenticated && (
          <div className="sidebar-footer">
            <div className="user-info">
              <span className="user-email">{user?.email}</span>
              {user?.is_external && (
                <span className="badge badge-external">Participants Registry User</span>
              )}
              <button className="nav-link nav-btn logout-btn" onClick={logout}>
                <NavIcon name="exit_to_app" />
                Logout
              </button>
            </div>
          </div>
        )}
      </aside>

      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
