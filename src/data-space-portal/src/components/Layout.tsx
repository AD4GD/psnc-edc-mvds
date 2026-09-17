import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

const navClass = ({ isActive }: { isActive: boolean }) => (isActive ? "nav-link active" : "nav-link");

export function Layout() {
  const { authenticated, user, login, logout } = useAuth();

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <NavLink to="/" className="brand">
            <img
              className="brand-mark"
              src="/logo.png"
              alt="SAGE"
              onError={(e) => {
                (e.target as HTMLImageElement).style.display = "none";
              }}
            />
            <span className="brand-text">
              <span className="brand-name">SAGE</span>
              <span className="brand-sub">Data Space Portal</span>
            </span>
          </NavLink>
        </div>

        <nav className="sidebar-nav">
          <NavLink to="/" className={navClass} end>
            <span className="material-icons">home</span>
            Home
          </NavLink>

          {!authenticated && (
            <>
              <NavLink to="/register" className={navClass}>
                <span className="material-icons">how_to_reg</span>
                Register
              </NavLink>
              <button className="nav-link nav-btn" onClick={login}>
                <span className="material-icons">login</span>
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
                    <span className="material-icons">dashboard</span>
                    Overview
                  </NavLink>
                  <NavLink to="/connectors" className={navClass}>
                    <span className="material-icons">hub</span>
                    Connectors
                  </NavLink>
                  <NavLink to="/request-vc" className={navClass}>
                    <span className="material-icons">badge</span>
                    Verifiable Credentials
                  </NavLink>
                </>
              )}

              {user?.is_admin && (
                <>
                  <NavLink to="/dashboard" className={navClass}>
                    <span className="material-icons">dashboard</span>
                    Dashboard
                  </NavLink>
                  <div className="nav-section">Admin</div>
                  <NavLink to="/admin/registrations" className={navClass}>
                    <span className="material-icons">assignment_turned_in</span>
                    Registrations
                  </NavLink>
                  <NavLink to="/admin/participants" className={navClass}>
                    <span className="material-icons">groups</span>
                    Participants
                  </NavLink>
                  <NavLink to="/admin/federated-catalog" className={navClass}>
                    <span className="material-icons">travel_explore</span>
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
                <span className="material-icons">exit_to_app</span>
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
