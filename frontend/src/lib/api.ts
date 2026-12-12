import {
  clearAuthTokens,
  getAccessToken,
  getRefreshToken,
  setAuthTokens,
} from "@/lib/auth";
import type { TokenResponse } from "@/types";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;

  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (!res.ok) {
          clearAuthTokens();
          return null;
        }
        const data = (await res.json()) as TokenResponse;
        setAuthTokens(data.access_token, data.refresh_token);
        return data.access_token;
      } catch {
        clearAuthTokens();
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOnAuth = true
): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401 && retryOnAuth && !path.includes("/auth/")) {
    const newAccess = await attemptTokenRefresh();
    if (newAccess) {
      return apiRequest<T>(path, options, false);
    }
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((e: { msg?: string }) => e.msg || "Validation error").join(", ");
      }
    } catch {
      // ignore json parse failure
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export interface StreamCallbacks {
  onConversation?: (data: {
    conversation_id: string;
    conversation_title: string;
    user_message: unknown;
  }) => void;
  onToolStart?: (data: {
    tool_call_id: string;
    name: string;
    arguments: Record<string, unknown>;
  }) => void;
  onToolResult?: (data: {
    tool_call_id: string;
    name: string;
    arguments: Record<string, unknown>;
    success: boolean;
    result: Record<string, unknown>;
    error?: string | null;
  }) => void;
  onToken?: (delta: string) => void;
  onDone?: (data: {
    conversation_id: string;
    conversation_title: string;
    assistant_message: unknown;
    intents: string[];
    tool_executions: unknown[];
  }) => void;
  onError?: (detail: string) => void;
}

export async function streamAssistantChat(
  payload: { message: string; conversation_id?: string | null },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const send = async (token: string | null) =>
    fetch(`${API_BASE_URL}/api/v1/assistant/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        message: payload.message,
        conversation_id: payload.conversation_id || null,
        stream: true,
      }),
      signal,
    });

  let res = await send(getAccessToken());
  if (res.status === 401) {
    const newAccess = await attemptTokenRefresh();
    if (newAccess) {
      res = await send(newAccess);
    }
  }

  if (!res.ok || !res.body) {
    let detail = `Assistant request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err.detail) detail = String(err.detail);
    } catch {
      // ignore
    }
    callbacks.onError?.(detail);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const part of parts) {
      const lines = part.split("\n");
      let eventName = "message";
      const dataLines: string[] = [];

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }

      if (dataLines.length === 0) continue;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        if (eventName === "conversation") callbacks.onConversation?.(parsed);
        else if (eventName === "tool_start") callbacks.onToolStart?.(parsed);
        else if (eventName === "tool_result") callbacks.onToolResult?.(parsed);
        else if (eventName === "token") callbacks.onToken?.(parsed.delta || "");
        else if (eventName === "done") callbacks.onDone?.(parsed);
        else if (eventName === "error") callbacks.onError?.(parsed.detail || "Assistant error");
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
