import { useEffect } from "react";

import { useAuth } from "./auth/AuthContext";
import { AppShell } from "./components/AppShell";
import { Link, navigate, usePath } from "./lib/router";
import { AuthPage } from "./pages/AuthPage";
import { OverviewPage } from "./pages/OverviewPage";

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
    return isAuthPath ? <AuthPage mode={path === "/register" ? "register" : "login"} /> : null;
  }

  if (isAuthPath) return null;

  return (
    <AppShell user={state.user}>
      {path === "/" ? <OverviewPage user={state.user} /> : <NotFound />}
    </AppShell>
  );
}
