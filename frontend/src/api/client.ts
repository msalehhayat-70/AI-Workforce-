import type { TokenResponse } from "./types";

const BASE: string = import.meta.env?.VITE_API_URL ?? "/api/v1";

export interface ErrorDetail {
  field: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: ErrorDetail[];

  constructor(status: number, code: string, message: string, requestId?: string, details?: ErrorDetail[]) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

// Access token sirf memory mein rehta hai (localStorage mein nahi), taake XSS se chori na ho.
// Page reload ke baad refresh cookie se naya mil jata hai.
let accessToken: string | null = null;
let onSessionExpired: (() => void) | null = null;
let refreshInFlight: Promise<TokenResponse | null> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler;
}

export function resetClientForTests(): void {
  accessToken = null;
  onSessionExpired = null;
  refreshInFlight = null;
  refreshRateLimited = false;
}

async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.clone().json()) as {
      error?: { code?: string; message?: string; request_id?: string; details?: ErrorDetail[] };
    };
    const e = body.error;
    if (e) return new ApiError(res.status, e.code ?? "UNKNOWN", e.message ?? res.statusText, e.request_id, e.details);
  } catch {
    // JSON nahi tha; neeche generic error
  }
  // Proxy ya server ka 429 hamare JSON ke baghair bhi aa sakta hai: phir bhi rate-limit hi samjho.
  return new ApiError(res.status, res.status === 429 ? "RATE_LIMITED" : "UNKNOWN", res.statusText || "Request failed");
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined && init.body !== null && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  try {
    return await fetch(`${BASE}${path}`, { ...init, headers, credentials: "include" });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Cannot reach the server");
  }
}

/** Aakhri refresh 429 se fail hua? Tab user ka session theek hai, sirf bohat jaldi jaldi mang rahe the: logout nahi. */
let refreshRateLimited = false;

async function doRefresh(): Promise<TokenResponse | null> {
  refreshRateLimited = false;
  let res: Response;
  try {
    res = await fetch(`${BASE}/auth/refresh`, { method: "POST", credentials: "include" });
  } catch {
    return null;
  }
  if (res.status === 429) {
    refreshRateLimited = true;
    return null;
  }
  if (!res.ok) {
    accessToken = null;
    return null;
  }
  const data = (await res.json()) as TokenResponse;
  accessToken = data.access_token;
  return data;
}

/**
 * Session refresh. Ek waqt mein sirf ek refresh request jati hai; baaki callers usi ka intezar karte hain.
 * Zaroori hai kyunke backend ke rotation rule ke mutabiq ek hi refresh token do baar bhejna session kharab kar deta hai.
 */
export function refreshSession(): Promise<TokenResponse | null> {
  if (refreshInFlight === null) {
    refreshInFlight = doRefresh().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

/**
 * Live stream ke liye: seedhi `Response` (JSON nahi). Auth wahi Bearer header; 401 par ek dafa refresh phir dobara.
 * Browser ka EventSource header nahi bhej sakta, is liye stream fetch se parhi jati hai.
 */
export async function apiStream(path: string, init: RequestInit = {}): Promise<Response> {
  let res = await send(path, init);
  if (res.status === 401) {
    const session = await refreshSession();
    if (session === null) {
      if (refreshRateLimited) throw new ApiError(429, "RATE_LIMITED", "Too many requests");
      onSessionExpired?.();
      throw await toApiError(res);
    }
    res = await send(path, init);
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export interface FetchOptions {
  /** false: 401 par refresh na karo (login/register/health ke liye). */
  refresh?: boolean;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}, options: FetchOptions = {}): Promise<T> {
  const canRefresh = options.refresh ?? true;
  let res = await send(path, init);

  if (res.status === 401 && canRefresh) {
    const session = await refreshSession();
    if (session === null) {
      if (refreshRateLimited) throw new ApiError(429, "RATE_LIMITED", "Too many requests");
      onSessionExpired?.();
      throw await toApiError(res);
    }
    res = await send(path, init);
  }

  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
