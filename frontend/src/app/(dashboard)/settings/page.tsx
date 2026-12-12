"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Globe, Loader2, Save } from "lucide-react";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { usePushNotifications } from "@/hooks/use-push-notifications";
import { detectBrowserTimezone } from "@/lib/auth";
import { settingsFormSchema, type SettingsFormValues } from "@/lib/validations";
import { settingsApi } from "@/services/nexa-api";

const COMMON_TIMEZONES = [
  "UTC",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Paris",
  "Asia/Dubai",
  "Asia/Karachi",
  "Asia/Kolkata",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Sydney",
];

const REMINDER_OPTIONS = [
  { label: "One hour before (default)", value: 60 },
  { label: "Thirty minutes before", value: 30 },
  { label: "Fifteen minutes before", value: 15 },
  { label: "At the task time", value: 0 },
];

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const push = usePushNotifications();

  const { data, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: settingsApi.get,
  });

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isDirty },
  } = useForm<SettingsFormValues>({
    resolver: zodResolver(settingsFormSchema),
    defaultValues: {
      full_name: "",
      timezone: "UTC",
      default_reminder_minutes: 60,
      in_app_notifications_enabled: true,
      push_notifications_enabled: false,
      email_notifications_enabled: false,
    },
  });

  useEffect(() => {
    if (data) {
      reset({
        full_name: data.full_name,
        timezone: data.timezone,
        default_reminder_minutes: data.default_reminder_minutes,
        in_app_notifications_enabled: data.in_app_notifications_enabled,
        push_notifications_enabled: data.push_notifications_enabled,
        email_notifications_enabled: data.email_notifications_enabled,
      });
    }
  }, [data, reset]);

  const mutation = useMutation({
    mutationFn: settingsApi.update,
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Preferences saved");
    },
    onError: (err: Error) => toast.error(err.message || "Failed to save settings"),
  });

  if (isLoading || !data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-64 w-full rounded-lg" />
        <Skeleton className="h-64 w-full rounded-lg" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
          Settings
        </h1>
        <p className="mt-0.5 text-xs text-zinc-500">
          Configure your profile, timezone, default reminders, and notification channels.
        </p>
      </div>

      <form
        onSubmit={handleSubmit((vals) => mutation.mutate(vals))}
        className="space-y-6"
      >
        {/* Profile & Timezone */}
        <Card>
          <CardHeader>
            <CardTitle>Profile & Timezone</CardTitle>
            <CardDescription>
              Nexa uses your IANA timezone to resolve natural-language dates and schedule reminders accurately.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" {...register("full_name")} />
                {errors.full_name && (
                  <p className="text-xs text-red-600">{errors.full_name.message}</p>
                )}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="email">Email</Label>
                <Input id="email" value={data.email} disabled className="bg-zinc-50" />
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="timezone">Timezone (IANA)</Label>
                <button
                  type="button"
                  onClick={() =>
                    setValue("timezone", detectBrowserTimezone(), { shouldDirty: true })
                  }
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-600 hover:text-zinc-950 cursor-pointer"
                >
                  <Globe className="h-3 w-3" />
                  Detect browser timezone
                </button>
              </div>
              <Input
                id="timezone"
                list="common-timezones"
                placeholder="America/New_York"
                {...register("timezone")}
              />
              <datalist id="common-timezones">
                {COMMON_TIMEZONES.map((tz) => (
                  <option key={tz} value={tz} />
                ))}
              </datalist>
              {errors.timezone && (
                <p className="text-xs text-red-600">{errors.timezone.message}</p>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Reminder Defaults */}
        <Card>
          <CardHeader>
            <CardTitle>Default Reminder Lead Time</CardTitle>
            <CardDescription>
              Choose when Nexa should remind you before a task deadline by default.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-2">
              {REMINDER_OPTIONS.map((opt) => {
                const selected = watch("default_reminder_minutes") === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() =>
                      setValue("default_reminder_minutes", opt.value, {
                        shouldDirty: true,
                      })
                    }
                    className={`rounded-lg border px-3 py-2.5 text-left text-xs font-medium transition-colors cursor-pointer ${
                      selected
                        ? "border-zinc-900 bg-zinc-900 text-white"
                        : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="custom-minutes">
                Custom lead time (minutes before deadline)
              </Label>
              <Input
                id="custom-minutes"
                type="number"
                min={0}
                max={10080}
                className="max-w-xs"
                {...register("default_reminder_minutes", { valueAsNumber: true })}
              />
              {errors.default_reminder_minutes && (
                <p className="text-xs text-red-600">
                  {errors.default_reminder_minutes.message}
                </p>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Notification Channels */}
        <Card>
          <CardHeader>
            <CardTitle>Notification Channels</CardTitle>
            <CardDescription>
              Control how Nexa delivers task reminders.
            </CardDescription>
          </CardHeader>
          <CardContent className="divide-y divide-zinc-100">
            <div className="flex items-center justify-between py-3 first:pt-0">
              <div>
                <p className="text-sm font-medium text-zinc-900">
                  In-app notifications
                </p>
                <p className="text-xs text-zinc-500">
                  Always available in the Notifications center with unread badge.
                </p>
              </div>
              <Switch
                checked={watch("in_app_notifications_enabled")}
                onCheckedChange={(v) =>
                  setValue("in_app_notifications_enabled", v, { shouldDirty: true })
                }
              />
            </div>

            <div className="flex items-center justify-between gap-4 py-3">
              <div>
                <div className="flex items-center gap-2">
                  <p className="text-sm font-medium text-zinc-900">
                    Browser push notifications
                  </p>
                  <Badge variant={data.vapid_configured ? "success" : "outline"}>
                    {data.vapid_configured ? "VAPID ready" : "Not configured"}
                  </Badge>
                </div>
                <p className="text-xs text-zinc-500">
                  Active subscriptions on your account: {data.push_subscriptions_count}.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {!push.isSubscribed &&
                  push.permission !== "unsupported" &&
                  push.permission !== "denied" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={push.isLoading}
                      onClick={() => void push.subscribe()}
                    >
                      <Bell className="h-3.5 w-3.5" />
                      Subscribe
                    </Button>
                  )}
                <Switch
                  checked={watch("push_notifications_enabled")}
                  onCheckedChange={(v) =>
                    setValue("push_notifications_enabled", v, { shouldDirty: true })
                  }
                />
              </div>
            </div>

            <div className="flex items-center justify-between py-3 last:pb-0">
              <div>
                <div className="flex items-center gap-2">
                  <p className="text-sm font-medium text-zinc-900">
                    Email notifications
                  </p>
                  <Badge variant={data.smtp_configured ? "success" : "outline"}>
                    {data.smtp_configured ? "SMTP ready" : "SMTP optional"}
                  </Badge>
                </div>
                <p className="text-xs text-zinc-500">
                  Receive reminder emails at {data.email} as a fallback channel.
                </p>
              </div>
              <Switch
                checked={watch("email_notifications_enabled")}
                onCheckedChange={(v) =>
                  setValue("email_notifications_enabled", v, { shouldDirty: true })
                }
              />
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <Button type="submit" disabled={mutation.isPending || !isDirty}>
            {mutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Save preferences
          </Button>
        </div>
      </form>
    </div>
  );
}
