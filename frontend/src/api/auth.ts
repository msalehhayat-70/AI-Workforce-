import { apiFetch, setAccessToken } from "./client";
import type { DbHealthResponse, HealthResponse, TokenResponse, User } from "./types";

export async function login(email: string, password: string): Promise<TokenResponse> {
  const data = await apiFetch<TokenResponse>(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    { refresh: false },
  );
  setAccessToken(data.access_token);
  return data;
}

/** Sirf account banata hai. Session nahi milta: user ko iske baad sign in karna hota hai. */
export function register(email: string, password: string, name: string): Promise<User> {
  return apiFetch<User>(
    "/auth/register",
    { method: "POST", body: JSON.stringify({ email, password, name }) },
    { refresh: false },
  );
}

export async function logout(): Promise<void> {
  try {
    await apiFetch<void>("/auth/logout", { method: "POST" }, { refresh: false });
  } finally {
    setAccessToken(null);
  }
}

export function getHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health", {}, { refresh: false });
}

export function getDbHealth(): Promise<DbHealthResponse> {
  return apiFetch<DbHealthResponse>("/health/db", {}, { refresh: false });
}
