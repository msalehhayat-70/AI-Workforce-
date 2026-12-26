import { useEffect } from "react";

import { useAuth } from "./auth/AuthContext";
import { AppShell } from "./components/AppShell";
import { Link, navigate, usePath } from "./lib/router";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { AuthPage } from "./pages/AuthPage";
import { HistoryPage } from "./pages/HistoryPage";
import { MemoryPage } from "./pages/MemoryPage";
import { NewTaskPage } from "./pages/NewTaskPage";
import { OverviewPage } from "./pages/OverviewPage";
import { TaskDetailPage } from "./pages/TaskDetailPage";
import { UsagePage } from "./pages/UsagePage";

const TASK_PATH = /^\/tasks\/([0-9a-f-]{36})$/i;

function routeFor(path: string, user: import("./api/types").User) {
  if (path === "/") return <OverviewPage user={user} />;
  if (path === "/tasks/new") return <NewTaskPage />;
  if (path === "/tasks") return <HistoryPage />;
  if (path === "/approvals") return <ApprovalsPage />;
  if (path === "/usage") return <UsagePage />;
  if (path === "/memory") return <MemoryPage />;
  const m = TASK_PATH.exec(path);
  if (m) return <TaskDetailPage key={m[1]} id={m[1]!} />;
  return <NotFound />;
}

function NotFound() {
  return (
    <div className="page">
      <h1 className="page-title">Page not found</h1>
      <p className="page-sub">
        That address does not exist. <Link to="/">Go to the overview</Link>.
      </p>
    </div>
  );
}

export function App() {
  const { state } = useAuth();
  const path = usePath();
  const isAuthPath = path === "/login" || path === "/register";

  // Login ke baghair andar ke pages nahi; login ke baad login/register page nahi.
  useEffect(() => {
    if (state.status === "anonymous" && !isAuthPath) navigate("/login", true);
    if (state.status === "authenticated" && isAuthPath) navigate("/", true);
  }, [state.status, isAuthPath]);

  if (state.status === "loading") {
    return (
      <div className="splash" role="status">
        Loading…
      </div>
    );
  }

  if (state.status === "anonymous") {
    return isAuthPath ? <AuthPage key={path} mode={path === "/register" ? "register" : "login"} /> : null;
  }

  if (isAuthPath) return null;

  return (
    <AppShell user={state.user}>
      {routeFor(path, state.user)}
    </AppShell>
  );
}
