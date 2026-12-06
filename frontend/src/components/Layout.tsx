import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", roles: ["viewer", "facility_manager", "supply_officer"] },
  { to: "/stockout", label: "Stockout Risk", roles: ["viewer", "facility_manager", "supply_officer"] },
  { to: "/expiry", label: "Expiry", roles: ["viewer", "facility_manager", "supply_officer"] },
  {
    to: "/redistribution",
    label: "Redistribution",
    roles: ["viewer", "facility_manager", "supply_officer"],
  },
  {
    to: "/procurement",
    label: "Procurement",
    roles: ["viewer", "facility_manager", "supply_officer"],
  },
  { to: "/insights", label: "Decision Insights", roles: ["viewer", "facility_manager", "supply_officer"] },
  { to: "/demo", label: "Demo Scenario", roles: ["viewer", "facility_manager", "supply_officer"] },
  { to: "/audit", label: "Audit Log", roles: ["supply_officer"] },
];

export function Layout() {
  const { user, asOfDate, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className="app-header">
        <div className="header-inner">
          <Link to="/" className="brand-title">
            MedFlow AI — Medicine Supply Intelligence
          </Link>
          {user && (
            <div className="header-meta">
              <span>
                Simulation date: <strong>{asOfDate ?? "—"}</strong>
              </span>
              <span>
                Signed in as <strong>{user.username}</strong> ({user.role})
              </span>
              <button type="button" className="btn-nav-logout" onClick={() => void handleLogout()}>
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>

      {user && (
        <nav className="primary-nav" aria-label="Primary navigation">
          <ul className="nav-list">
            {NAV_ITEMS.filter((item) => item.roles.includes(user.role)).map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) =>
                    isActive ? "nav-link nav-link-active" : "nav-link"
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}

      <main id="main-content" className="app-main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="app-footer">
        MedFlow AI runs on simulated non-patient data only. All transfer and procurement proposals
        require authorized human approval before execution.
      </footer>
    </div>
  );
}
