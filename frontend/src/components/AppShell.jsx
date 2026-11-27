import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function getRoleNav(role, badgeCount) {
  if (role === "Student") {
    return [
      { label: "Catalog", to: "/student/catalog" },
      { label: "My Loans", to: "/student/loans" },
      { label: "My Requests", to: "/student/requests" },
      { label: badgeCount > 0 ? `Notifications (${badgeCount})` : "Notifications", to: "/student/notifications" },
    ];
  }
  if (role === "Technician") {
    return [
      { label: "Dashboard", to: "/tech/dashboard" },
      { label: "Requests", to: "/tech/requests" },
      { label: "Check-out", to: "/tech/checkout" },
      { label: "Returns", to: "/tech/returns" },
      { label: "Borrow Log", to: "/tech/borrow-log" },
      { label: "Inventory", to: "/tech/inventory" },
      { label: "Reports", to: "/tech/reports" },
      { label: badgeCount > 0 ? `Alerts (${badgeCount})` : "Alerts", to: "/tech/alerts" },
    ];
  }
  if (role === "Instructor") {
    return [
      { label: "Catalog", to: "/instructor/catalog" },
      { label: "Course Quotas", to: "/instructor/quotas" },
      { label: badgeCount > 0 ? `Notifications (${badgeCount})` : "Notifications", to: "/instructor/notifications" },
    ];
  }
  if (role === "Administrator") {
    return [
      { label: "Users", to: "/admin/users" },
      { label: "Categories", to: "/admin/categories" },
      { label: "Inventory", to: "/admin/inventory" },
      { label: "Settings", to: "/admin/settings" },
      { label: "Audit log", to: "/admin/audit-log" },
      { label: "Reports", to: "/admin/reports" },
    ];
  }
  return [];
}

export default function AppShell({ title, screenNumber, children }) {
  const { user, badgeCount, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const navItems = user ? getRoleNav(user.role, badgeCount) : [];

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-canvas">
      {/* Dark-Blue Title Bar (SRS Section 3.1) */}
      <header className="bg-navy text-white shadow">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-4 py-2.5">
          <div className="min-w-0 truncate text-base font-bold tracking-tight sm:text-lg">
            USI-BS — {title}
          </div>
          <div className="flex shrink-0 items-center gap-3">
            {screenNumber && (
              <span className="hidden text-xs text-blue-200 sm:inline">
                Screen {screenNumber}
              </span>
            )}
            {user && (
              <Link
                to="/profile"
                title="Profile and Security (Screen 3)"
                className="flex h-8 w-8 items-center justify-center overflow-hidden rounded-full border-2 border-gold bg-steel text-xs font-bold text-white transition hover:opacity-90"
              >
                {user.avatar_url ? (
                  <img src={user.avatar_url} alt={user.full_name} className="h-full w-full object-cover" />
                ) : (
                  user.initials || "U"
                )}
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Role-Specific Navigation Bar */}
      {user && (
        <nav className="border-b border-line bg-navbg">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-4">
            <div className="flex items-center gap-1 overflow-x-auto py-1 sm:gap-5">
              {navItems.map((item) => {
                const active =
                  location.pathname === item.to ||
                  (item.to !== "/tech/dashboard" && location.pathname.startsWith(item.to + "/"));
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    className={`whitespace-nowrap border-b-2 px-2 py-2 text-sm transition ${
                      active
                        ? "border-gold font-bold text-navy"
                        : "border-transparent font-medium text-ink hover:text-steel"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="shrink-0 whitespace-nowrap rounded px-2 py-1.5 text-sm font-medium text-ink hover:bg-white/60 hover:text-red-700"
            >
              Logout
            </button>
          </div>
        </nav>
      )}

      {/* Main Content Container */}
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </div>
  );
}
