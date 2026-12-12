"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bell,
  BellOff,
  BellRing,
  Check,
  CheckCheck,
  Clock,
  Loader2,
  Mail,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/hooks/use-auth";
import { usePushNotifications } from "@/hooks/use-push-notifications";
import { cn, formatDateTime } from "@/lib/utils";
import { notificationsApi } from "@/services/nexa-api";
import type { NotificationStatus } from "@/types";

const STATUS_TABS: Array<{ id: string; label: string }> = [
  { id: "", label: "All" },
  { id: "scheduled", label: "Scheduled" },
  { id: "sent", label: "Sent" },
  { id: "failed", label: "Failed" },
  { id: "cancelled", label: "Cancelled" },
];

function statusBadgeVariant(status: NotificationStatus) {
  if (status === "sent") return "success";
  if (status === "scheduled" || status === "processing") return "medium";
  if (status === "failed") return "urgent";
  return "outline";
}

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const { data: user } = useCurrentUser();
  const push = usePushNotifications();
  const [statusFilter, setStatusFilter] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["notifications", "list", statusFilter],
    queryFn: () =>
      notificationsApi.list({
        status: statusFilter || undefined,
        page: 1,
        page_size: 40,
      }),
  });

  const markReadMutation = useMutation({
    mutationFn: notificationsApi.markRead,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const markAllReadMutation = useMutation({
    mutationFn: notificationsApi.markAllRead,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(res.message);
    },
    onError: (err: Error) => toast.error(err.message),
  });

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            Notifications
          </h1>
          <p className="mt-0.5 text-xs text-zinc-500">
            Monitor scheduled task reminders, delivery history, and browser push status.
          </p>
        </div>
        {(data?.unread_count ?? 0) > 0 && (
          <Button
            size="sm"
            variant="outline"
            disabled={markAllReadMutation.isPending}
            onClick={() => markAllReadMutation.mutate()}
          >
            <CheckCheck className="h-3.5 w-3.5" />
            Mark all read ({data?.unread_count})
          </Button>
        )}
      </div>

      {/* Browser Push Status Banner */}
      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-700">
              {push.isSubscribed ? (
                <BellRing className="h-4 w-4 text-emerald-600" />
              ) : push.permission === "denied" ||
                push.permission === "unsupported" ? (
                <BellOff className="h-4 w-4 text-amber-600" />
              ) : (
                <Bell className="h-4 w-4" />
              )}
            </div>
            <div>
              <p className="text-sm font-medium text-zinc-900">
                Browser Push Notifications
              </p>
              {push.permission === "unsupported" && (
                <p className="mt-0.5 text-xs text-amber-700">
                  Your current browser does not support Web Push notifications. In-app
                  notifications remain active, or you can enable email reminders in{" "}
                  <Link href="/settings" className="underline">
                    Settings
                  </Link>
                  .
                </p>
              )}
              {push.permission === "denied" && (
                <p className="mt-0.5 text-xs text-amber-700">
                  Browser notification permission is blocked for this site. Re-enable it in
                  browser site settings, or use in-app and email notifications instead.
                </p>
              )}
              {(push.permission === "prompt" || push.permission === "granted") && (
                <p className="mt-0.5 text-xs text-zinc-500">
                  {push.isSubscribed
                    ? "This device is subscribed to receive background reminder alerts via Service Worker."
                    : "Enable browser push notifications to get reminded even when Nexa is in the background."}
                </p>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {push.permission === "unsupported" || push.permission === "denied" ? (
              <Button asChild size="sm" variant="outline">
                <Link href="/settings">
                  <Mail className="h-3.5 w-3.5" />
                  Configure Email Fallback
                </Link>
              </Button>
            ) : push.isSubscribed ? (
              <Button
                size="sm"
                variant="outline"
                disabled={push.isLoading}
                onClick={() => void push.unsubscribe()}
              >
                {push.isLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Disable on this device
              </Button>
            ) : (
              <Button
                size="sm"
                disabled={push.isLoading}
                onClick={() => void push.subscribe()}
              >
                {push.isLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Enable Browser Push
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-1 rounded-lg border border-zinc-200/80 bg-white p-1 w-fit">
        {STATUS_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setStatusFilter(tab.id)}
            className={cn(
              "rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
              statusFilter === tab.id
                ? "bg-zinc-900 text-white"
                : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Notifications List */}
      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-20 w-full rounded-lg" />
          ))}
        </div>
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="No notifications yet"
          description="When you schedule tasks with deadlines, reminders will appear here with full delivery status."
        />
      ) : (
        <Card className="divide-y divide-zinc-100 overflow-hidden">
          {data.items.map((item) => (
            <div
              key={item.id}
              className={cn(
                "flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-start sm:justify-between",
                !item.is_read && item.status === "sent" && "bg-zinc-50/80"
              )}
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  {!item.is_read && item.status === "sent" && (
                    <span className="h-2 w-2 rounded-full bg-zinc-900" />
                  )}
                  <p className="text-sm font-medium text-zinc-900">{item.title}</p>
                  <Badge variant={statusBadgeVariant(item.status)}>
                    {item.status}
                  </Badge>
                  <Badge variant="outline">{item.channel}</Badge>
                </div>

                <p className="text-xs text-zinc-600">{item.message}</p>

                <div className="flex flex-wrap items-center gap-3 text-[11px] text-zinc-400">
                  {item.scheduled_for && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      Scheduled: {formatDateTime(item.scheduled_for, user?.timezone)}
                    </span>
                  )}
                  {item.sent_at && (
                    <span>
                      Delivered: {formatDateTime(item.sent_at, user?.timezone)}
                    </span>
                  )}
                  {item.retry_count > 0 && (
                    <span>
                      Retries: {item.retry_count}/{item.max_retries}
                    </span>
                  )}
                </div>

                {item.last_error && (
                  <p className="flex items-center gap-1.5 text-[11px] text-amber-700">
                    <AlertTriangle className="h-3 w-3 shrink-0" />
                    {item.last_error}
                  </p>
                )}
              </div>

              {!item.is_read && item.status === "sent" && (
                <Button
                  size="sm"
                  variant="ghost"
                  className="shrink-0 self-start text-xs"
                  onClick={() => markReadMutation.mutate(item.id)}
                >
                  <Check className="h-3.5 w-3.5" />
                  Mark read
                </Button>
              )}
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
