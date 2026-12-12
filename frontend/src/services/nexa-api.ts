import { apiRequest } from "@/lib/api";
import type {
  ConversationDetail,
  ConversationSummary,
  DashboardSummary,
  Note,
  NoteCreatePayload,
  NoteUpdatePayload,
  NotificationItem,
  NotificationListResponse,
  PaginatedResponse,
  PushSubscriptionItem,
  Task,
  TaskCompleteResponse,
  TaskCreatePayload,
  TaskUpdatePayload,
  TokenResponse,
  User,
  UserSettings,
} from "@/types";

export const authApi = {
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    timezone: string;
  }) =>
    apiRequest<TokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiRequest<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: (refreshToken?: string | null) =>
    apiRequest<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken || null }),
    }),

  me: () => apiRequest<User>("/api/v1/auth/me"),
};

export const dashboardApi = {
  getSummary: () => apiRequest<DashboardSummary>("/api/v1/dashboard/summary"),
};

export const tasksApi = {
  list: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaginatedResponse<Task>>(`/api/v1/tasks${suffix}`);
  },
  get: (id: string) => apiRequest<Task>(`/api/v1/tasks/${id}`),
  create: (payload: TaskCreatePayload) =>
    apiRequest<Task>("/api/v1/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  update: (id: string, payload: TaskUpdatePayload) =>
    apiRequest<Task>(`/api/v1/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  complete: (id: string) =>
    apiRequest<TaskCompleteResponse>(`/api/v1/tasks/${id}/complete`, {
      method: "POST",
    }),
  delete: (id: string) =>
    apiRequest<{ message: string }>(`/api/v1/tasks/${id}`, {
      method: "DELETE",
    }),
};

export const notesApi = {
  list: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PaginatedResponse<Note>>(`/api/v1/notes${suffix}`);
  },
  search: (q: string) =>
    apiRequest<Note[]>(`/api/v1/notes/search?q=${encodeURIComponent(q)}`),
  get: (id: string) => apiRequest<Note>(`/api/v1/notes/${id}`),
  create: (payload: NoteCreatePayload) =>
    apiRequest<Note>("/api/v1/notes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  update: (id: string, payload: NoteUpdatePayload) =>
    apiRequest<Note>(`/api/v1/notes/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  delete: (id: string) =>
    apiRequest<{ message: string }>(`/api/v1/notes/${id}`, {
      method: "DELETE",
    }),
};

export const assistantApi = {
  listConversations: () =>
    apiRequest<ConversationSummary[]>("/api/v1/assistant/conversations"),
  getConversation: (id: string) =>
    apiRequest<ConversationDetail>(`/api/v1/assistant/conversations/${id}`),
  deleteConversation: (id: string) =>
    apiRequest<{ message: string }>(`/api/v1/assistant/conversations/${id}`, {
      method: "DELETE",
    }),
  transcribeAudio: (blob: Blob) => {
    const formData = new FormData();
    formData.append("file", blob, "voice-note.webm");
    return apiRequest<{ text: string; provider: string }>(
      "/api/v1/assistant/transcribe",
      {
        method: "POST",
        body: formData,
      }
    );
  },
};

export const notificationsApi = {
  list: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) {
        qs.set(k, String(v));
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<NotificationListResponse>(`/api/v1/notifications${suffix}`);
  },
  markRead: (id: string) =>
    apiRequest<NotificationItem>(`/api/v1/notifications/${id}/read`, {
      method: "PATCH",
    }),
  markAllRead: () =>
    apiRequest<{ message: string }>("/api/v1/notifications/read-all", {
      method: "POST",
    }),
  getVapidKey: () =>
    apiRequest<{ public_key: string | null; configured: boolean }>(
      "/api/v1/notifications/vapid-public-key"
    ),
  listPushSubscriptions: () =>
    apiRequest<PushSubscriptionItem[]>("/api/v1/notifications/push-subscriptions"),
  createPushSubscription: (payload: {
    endpoint: string;
    keys: { p256dh: string; auth: string };
    user_agent?: string;
  }) =>
    apiRequest<PushSubscriptionItem>("/api/v1/notifications/push-subscriptions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deletePushSubscription: (id: string) =>
    apiRequest<{ message: string }>(
      `/api/v1/notifications/push-subscriptions/${id}`,
      { method: "DELETE" }
    ),
};

export const settingsApi = {
  get: () => apiRequest<UserSettings>("/api/v1/settings"),
  update: (payload: Partial<UserSettings>) =>
    apiRequest<UserSettings>("/api/v1/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};
