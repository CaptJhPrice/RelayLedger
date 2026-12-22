import { useState } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Webhook,
  FlaskConical,
  ChartNoAxesCombined,
  GitCompareArrows,
  Users,
  ScrollText,
  Settings,
  ServerCog,
  Layers,
  AlertTriangle,
  BookOpen,
  LogOut,
  Menu,
  ChevronDown,
  ShieldCheck,
} from "lucide-react";
import { useAuth, useTenant } from "../auth/context";
import { Brand } from "../design/brand";
import { ThemeButton } from "../design/theme";
import { ErrorState, Loading } from "../design/ui";
import { errorMessage } from "../api/client";

export function RequireAuth() {
  const { user, loading, unavailable, refresh } = useAuth();
  const location = useLocation();
  if (loading)
    return (
      <main id="main" className="center-content">
        <Loading label="Checking session" />
      </main>
    );
  if (unavailable)
    return (
      <main id="main" className="center-content">
        <ErrorState
          message="Local API is unavailable."
          retry={() => void refresh()}
        />
      </main>
    );
  if (!user)
    return (
      <Navigate
        to="/login"
        state={{ from: location.pathname + location.search }}
        replace
      />
    );
  return <Outlet />;
}
const navigation = [
  {
    heading: "Workspace",
    items: [
      { to: "/overview", label: "Overview", icon: LayoutDashboard },
      { to: "/events", label: "Events", icon: Webhook },
    ],
  },
  {
    heading: "Operations",
    items: [
      { to: "/workers", label: "Workers", icon: ServerCog },
      { to: "/queues", label: "Queues", icon: Layers },
      { to: "/dead-letters", label: "Dead letters", icon: AlertTriangle },
    ],
  },
  {
    heading: "Administration",
    items: [
      { to: "/tenants", label: "Tenants", icon: Users },
      { to: "/audit", label: "Audit", icon: ScrollText },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
  {
    heading: "Demonstration",
    items: [
      { to: "/lab", label: "Lab", icon: FlaskConical },
      { to: "/benchmarks", label: "Benchmarks", icon: ChartNoAxesCombined },
      { to: "/compare", label: "Compare", icon: GitCompareArrows },
    ],
  },
  {
    heading: "Resources",
    items: [{ to: "/api-docs", label: "API reference", icon: BookOpen }],
  },
];

export function Shell() {
  const { user, signOut } = useAuth();
  const { tenant, selectTenant } = useTenant();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function logout() {
    try {
      await signOut();
    } catch (error) {
      setError(errorMessage(error));
    }
  }
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (open ? "sidebar-open" : "")}>
        <Brand home="/overview" />
        <div className="workspace-selector">
          <label htmlFor="tenant-select">Workspace</label>
          {user?.memberships.length ? (
            <div className="select-wrap">
              <select
                id="tenant-select"
                value={tenant?.tenant_id ?? ""}
                onChange={(e) => selectTenant(e.target.value)}
              >
                {user.memberships.map((item) => (
                  <option key={item.tenant_id} value={item.tenant_id}>
                    {item.slug}
                  </option>
                ))}
              </select>
              <ChevronDown size={16} />
            </div>
          ) : (
            <div className="workspace-name">Platform administration</div>
          )}
          <span className="workspace-role">
            {tenant?.role ?? "platform administrator"}
          </span>
        </div>
        <nav aria-label="Main navigation" className="sidebar-nav">
          {navigation.map((group) => (
            <div className="nav-group" key={group.heading}>
              <h2>{group.heading}</h2>
              {group.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    isActive ? "nav-link active" : "nav-link"
                  }
                >
                  <Icon size={19} aria-hidden="true" />
                  {label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <ShieldCheck size={16} />
          <span>Local synthetic profile</span>
        </div>
      </aside>
      <div className="shell-body">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button menu-button"
              aria-expanded={open}
              aria-label="Toggle navigation"
              onClick={() => setOpen(!open)}
            >
              <Menu size={22} />
            </button>
            <Link to="/overview" className="breadcrumb">
              Console <span>/</span> {tenant?.slug ?? "Platform"}
            </Link>
          </div>
          <div className="topbar-right">
            <span className="user-name">{user?.login}</span>
            <ThemeButton />
            <button
              className="icon-button"
              title="Sign out"
              aria-label="Sign out"
              onClick={() => void logout()}
            >
              <LogOut size={19} />
            </button>
          </div>
        </header>
        <main id="main" className="main-content">
          {error && <ErrorState message={error} />}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
