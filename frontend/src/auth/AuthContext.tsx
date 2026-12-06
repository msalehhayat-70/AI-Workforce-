import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import * as authApi from "../api/auth";
import { refreshSession, setSessionExpiredHandler } from "../api/client";
import type { User } from "../api/types";

type AuthState = { status: "loading" } | { status: "anonymous" } | { status: "authenticated"; user: User };

interface AuthContextValue {
  state: AuthState;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  // App khulte hi refresh cookie se purana session wapas lene ki koshish.
  useEffect(() => {
    let active = true;
    refreshSession().then((session) => {
      if (active) setState(session ? { status: "authenticated", user: session.user } : { status: "anonymous" });
    });
    return () => {
      active = false;
    };
  }, []);

  // Kisi bhi request par session khatam ho jaye to login par wapas.
  useEffect(() => {
    setSessionExpiredHandler(() => setState({ status: "anonymous" }));
    return () => setSessionExpiredHandler(null);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const session = await authApi.login(email, password);
    setState({ status: "authenticated", user: session.user });
  }, []);

  const register = useCallback(async (email: string, password: string, name: string) => {
    const session = await authApi.register(email, password, name);
    setState({ status: "authenticated", user: session.user });
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setState({ status: "anonymous" });
    }
  }, []);

  const value = useMemo(() => ({ state, login, register, logout }), [state, login, register, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (ctx === null) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
