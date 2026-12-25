import type { AuthState } from "../types/auth";
import { ApiError } from "./client";

const API_BASE = "/api/v1/auth";

export async function fetchAuthState(): Promise<AuthState> {
  const response = await fetch(`${API_BASE}/me`, {
    credentials: "include",
  });
  if (!response.ok) {
    throw new ApiError(
      "Не удалось проверить статус авторизации.",
      response.status,
    );
  }
  return (await response.json()) as AuthState;
}

export async function loginWithSed(
  login: string,
  password: string,
): Promise<AuthState> {
  const response = await fetch(`${API_BASE}/login`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ login, password }),
  });

  if (!response.ok) {
    let detail = "Ошибка авторизации в СЭД.";
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // Игнорируем не-JSON тело
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as AuthState;
}

export async function logoutFromSed(): Promise<void> {
  await fetch(`${API_BASE}/logout`, {
    method: "POST",
    credentials: "include",
  });
}
