export interface User {
  id: string;
  email: string;
  name: string;
  role: "user" | "admin";
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment: string;
}

export interface DbHealthResponse {
  status: string;
  database: string;
}
