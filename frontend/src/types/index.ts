export type TaskPriority = "low" | "medium" | "high" | "urgent";
export type TaskStatus = "pending" | "in_progress" | "completed" | "cancelled";
export type NotificationStatus = "scheduled" | "processing" | "sent" | "failed" | "cancelled";

export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar_url: string | null;
  timezone: string;
  default_reminder_minutes: number;
  in_app_notifications_enabled: boolean;
  push_notifications_enabled: boolean;
  email_notifications_enabled: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface Task {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  due_date: string | null;
  due_time: string | null;
  due_at: string | null;
  timezone: string;
  priority: TaskPriority;
  status: TaskStatus;
  recurrence_rule: string | null;
  reminder_enabled: boolean;
  reminder_offset_minutes: number | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  is_overdue: boolean;
  next_reminder_at: string | null;
}

export interface TaskCreatePayload {
  title: string;
  description?: string | null;
  due_date?: string | null;
  due_time?: string | null;
  timezone?: string;
  priority?: TaskPriority;
  status?: TaskStatus;
  recurrence_rule?: string | null;
  reminder_enabled?: boolean;
  reminder_offset_minutes?: number | null;
}

export interface TaskUpdatePayload {
  title?: string;
  description?: string | null;
  due_date?: string | null;
  due_time?: string | null;
  clear_due_date?: boolean;
  timezone?: string;
  priority?: TaskPriority;
  status?: TaskStatus;
  recurrence_rule?: string | null;
  reminder_enabled?: boolean;
  reminder_offset_minutes?: number | null;
}

export interface TaskCompleteResponse {
  task: Task;
  next_occurrence: Task | null;
}

export interface Note {
  id: string;
  user_id: string;
  title: string;
  content: string;
  summary: string | null;
  category: string | null;
  tags: string[];
  is_pinned: boolean;
  created_at: string;
  updated_at: string;
}

export interface NoteCreatePayload {
  title: string;
  content: string;
  summary?: string | null;
  category?: string | null;
  tags?: string[];
  is_pinned?: boolean;
}

export interface NoteUpdatePayload {
  title?: string;
  content?: string;
  summary?: string | null;
  category?: string | null;
  tags?: string[];
  is_pinned?: boolean;
}

export interface ToolExecutionSummary {
  tool_call_id: string;
  name: string;
  arguments: Record<string, unknown>;
  success: boolean;
  result: Record<string, unknown>;
  error?: string | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "tool" | "system";
  content: string;
  tool_calls?: Array<Record<string, unknown>> | null;
  tool_results?: ToolExecutionSummary[] | null;
  intents?: string[] | null;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  last_message_at: string;
  created_at: string;
  message_count: number;
  preview: string | null;
}

export interface ConversationDetail {
  id: string;
  title: string;
  last_message_at: string;
  created_at: string;
  messages: ChatMessage[];
}

export interface NotificationItem {
  id: string;
  user_id: string;
  task_id: string | null;
  type: string;
  channel: string;
  title: string;
  message: string;
  scheduled_for: string | null;
  sent_at: string | null;
  status: NotificationStatus;
  is_read: boolean;
  read_at: string | null;
  retry_count: number;
  max_retries: number;
  last_error: string | null;
  delivery_attempts: Array<Record<string, unknown>>;
  created_at: string;
  updated_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PushSubscriptionItem {
  id: string;
  endpoint: string;
  user_agent: string | null;
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
}

export interface DashboardSummary {
  greeting: string;
  today_date: string;
  timezone: string;
  stats: {
    total_pending_tasks: number;
    tasks_due_today: number;
    overdue_tasks: number;
    completed_tasks: number;
    total_notes: number;
    unread_notifications: number;
  };
  due_today_tasks: Task[];
  overdue_tasks_list: Task[];
  upcoming_tasks: Task[];
  recent_notes: Note[];
  recent_conversations: ConversationSummary[];
  upcoming_reminders: NotificationItem[];
}

export interface UserSettings {
  full_name: string;
  email: string;
  avatar_url: string | null;
  timezone: string;
  default_reminder_minutes: number;
  in_app_notifications_enabled: boolean;
  push_notifications_enabled: boolean;
  email_notifications_enabled: boolean;
  vapid_configured: boolean;
  smtp_configured: boolean;
  push_subscriptions_count: number;
}
