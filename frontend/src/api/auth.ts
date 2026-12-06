import { apiFetch, setAccessToken } from "./client";
import type { DbHealthResponse, HealthResponse, TokenResponse } from "./types";

export async function login(email: string, password: string): Promise<TokenResponse> {
  const data = await apiFetch<TokenResponse>(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    { refresh: false },
  );
  setAccessToken(data.access_token);
  return data;
}

export async function register(email: string, password: string, name: string): Promise<TokenResponse> {
  const data = await apiFetch<TokenResponse>(
    "/auth/register",
    { method: "POST", body: JSON.stringify({ email, password, name }) },
    { refresh: false },
  );
  setAccessToken(data.access_token);
  return data;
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
