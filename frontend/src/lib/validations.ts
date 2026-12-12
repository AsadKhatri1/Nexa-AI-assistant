import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Please enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

export const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters").max(150),
  email: z.string().email("Please enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters").max(128),
  timezone: z.string().min(1).default("UTC"),
});

export const taskFormSchema = z.object({
  title: z.string().min(1, "Task title is required").max(255),
  description: z.string().max(5000).optional().or(z.literal("")),
  due_date: z.string().optional().or(z.literal("")),
  due_time: z.string().optional().or(z.literal("")),
  priority: z.enum(["low", "medium", "high", "urgent"]).default("medium"),
  status: z.enum(["pending", "in_progress", "completed", "cancelled"]).default("pending"),
  recurrence_rule: z.string().optional().or(z.literal("")),
  reminder_enabled: z.boolean().default(true),
  reminder_offset_minutes: z.coerce.number().int().min(0).max(10080).optional(),
});

export const noteFormSchema = z.object({
  title: z.string().min(1, "Note title is required").max(255),
  content: z.string().min(1, "Note content is required").max(50000),
  summary: z.string().max(2000).optional().or(z.literal("")),
  category: z.string().max(100).optional().or(z.literal("")),
  tagsInput: z.string().optional().or(z.literal("")),
  is_pinned: z.boolean().default(false),
});

export const settingsFormSchema = z.object({
  full_name: z.string().min(2, "Name is required").max(150),
  timezone: z.string().min(1, "Timezone is required"),
  default_reminder_minutes: z.coerce.number().int().min(0).max(10080),
  in_app_notifications_enabled: z.boolean(),
  push_notifications_enabled: z.boolean(),
  email_notifications_enabled: z.boolean(),
});

export type LoginFormValues = z.infer<typeof loginSchema>;
export type RegisterFormValues = z.infer<typeof registerSchema>;
export type TaskFormValues = z.infer<typeof taskFormSchema>;
export type NoteFormValues = z.infer<typeof noteFormSchema>;
export type SettingsFormValues = z.infer<typeof settingsFormSchema>;
