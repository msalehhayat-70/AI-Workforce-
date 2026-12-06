import type { ReactNode } from "react";

import type { User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Link, usePath } from "../lib/router";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const UPCOMING = ["New task", "History", "Approvals", "Agents", "Usage", "Settings"];

export function AppShell({ user, children }: { user: User; children: ReactNode }) {
  const { logout } = useAuth();
  const path = usePath();

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <Link to="/" className="sidebar-logo" aria-label="AI Virtual Workforce home">
          <Logo />
        </Link>
        <nav className="nav" aria-label="Main">
          <Link to="/" className="nav-item" aria-current={path === "/" ? "page" : undefined}>
            Overview
          </Link>
          {UPCOMING.map((label) => (
            <span key={label} className="nav-item nav-item-disabled" aria-disabled="true">
              {label}
              <span className="tag">Soon</span>
            </span>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="user">
            <span className="user-avatar" aria-hidden="true">
              {user.name.trim().charAt(0).toUpperCase()}
            </span>
            <span className="user-meta">
              <span className="user-name">{user.name}</span>
              <span className="user-email">{user.email}</span>
            </span>
          </div>
          <div className="sidebar-actions">
            <ThemeToggle />
            <button type="button" className="button button-quiet" onClick={() => void logout()}>
              Sign out
            </button>
          </div>
        </div>
      </aside>
      <main id="main" className="main" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
