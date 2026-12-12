"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  CheckCircle2,
  Circle,
  Clock,
  MessageSquare,
  Pin,
  Send,
  Sparkles,
  StickyNote,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/hooks/use-auth";
import { formatDateTime, formatRelativeDate } from "@/lib/utils";
import { dashboardApi, tasksApi } from "@/services/nexa-api";
import { useUIStore } from "@/stores/ui-store";
import type { TaskPriority } from "@/types";

const QUICK_PROMPTS = [
  "Remind me to submit my assignment tomorrow at 4 PM",
  "What do I have scheduled for tomorrow?",
  "Remember that the client prefers email communication",
];

function priorityVariant(p: TaskPriority) {
  return p;
}

export default function OverviewPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: user } = useCurrentUser();
  const setPendingAssistantPrompt = useUIStore(
    (s) => s.setPendingAssistantPrompt
  );
  const [promptInput, setPromptInput] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: dashboardApi.getSummary,
  });

  const completeMutation = useMutation({
    mutationFn: (taskId: string) => tasksApi.complete(taskId),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      if (res.next_occurrence) {
        toast.success("Completed! Next recurring task scheduled.");
      } else {
        toast.success("Task marked as completed");
      }
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const launchAssistant = (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed) {
      router.push("/assistant");
      return;
    }
    setPendingAssistantPrompt(trimmed);
    router.push("/assistant");
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-16 w-80" />
        <Skeleton className="h-28 w-full rounded-xl" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-lg" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-72 lg:col-span-2 rounded-lg" />
          <Skeleton className="h-72 rounded-lg" />
        </div>
      </div>
    );
  }

  if (isError || !data) {
    return (
      <EmptyState
        icon={AlertCircle}
        title="Unable to load dashboard"
        description="Check that the backend API is running and try refreshing."
        action={
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              queryClient.invalidateQueries({ queryKey: ["dashboard"] })
            }
          >
            Retry
          </Button>
        }
      />
    );
  }

  const firstName = user?.full_name.split(" ")[0] || "";

  return (
    <div className="space-y-6">
      {/* Greeting header */}
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-950">
            {data.greeting}
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Here&apos;s what needs your attention today ({data.today_date}).
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link href="/assistant">
            <Sparkles className="h-3.5 w-3.5" />
            Open AI Assistant
          </Link>
        </Button>
      </div>

      {/* Prominent AI Assistant Entry Point */}
      <Card className="border-zinc-200 bg-white">
        <CardContent className="p-4 sm:p-5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              launchAssistant(promptInput);
            }}
            className="flex flex-col gap-3"
          >
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-600">
              <Sparkles className="h-3.5 w-3.5 text-zinc-900" />
              <span>Ask Nexa to schedule tasks, save notes, or review your day</span>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                placeholder='Try "Tomorrow I have a meeting at 3 PM, and remember the client wants PDFs"'
                className="flex-1 rounded-lg border border-zinc-200 bg-zinc-50/70 px-3.5 py-2.5 text-sm text-zinc-900 placeholder:text-zinc-400 transition-colors focus:border-zinc-400 focus:bg-white focus:outline-none"
              />
              <Button type="submit" className="h-auto px-4">
                <Send className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Ask Nexa</span>
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => launchAssistant(q)}
                  className="rounded-md border border-zinc-200/80 bg-zinc-50 px-2.5 py-1 text-[11px] text-zinc-600 transition-colors hover:border-zinc-300 hover:bg-zinc-100 hover:text-zinc-900 cursor-pointer"
                >
                  {q}
                </button>
              ))}
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Metrics Row */}
      <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
        <MetricCard
          label="Pending tasks"
          value={data.stats.total_pending_tasks}
          sublabel="Active across workspace"
        />
        <MetricCard
          label="Due today"
          value={data.stats.tasks_due_today}
          sublabel={data.today_date}
        />
        <MetricCard
          label="Overdue"
          value={data.stats.overdue_tasks}
          sublabel={
            data.stats.overdue_tasks > 0 ? "Needs rescheduling" : "All caught up"
          }
          highlight={data.stats.overdue_tasks > 0 ? "danger" : undefined}
        />
        <MetricCard
          label="Completed"
          value={data.stats.completed_tasks}
          sublabel={`${data.stats.total_notes} saved notes`}
        />
      </div>

      {/* Main 2-column content */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 columns: Overdue + Upcoming Tasks */}
        <div className="space-y-6 lg:col-span-2">
          {data.overdue_tasks_list.length > 0 && (
            <Card className="border-red-200/70">
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <CardTitle className="flex items-center gap-2 text-red-700">
                  <AlertCircle className="h-4 w-4" />
                  Overdue tasks ({data.overdue_tasks_list.length})
                </CardTitle>
                <Link
                  href="/tasks?filter=overdue"
                  className="text-xs font-medium text-zinc-500 hover:text-zinc-900"
                >
                  View all
                </Link>
              </CardHeader>
              <CardContent className="divide-y divide-zinc-100">
                {data.overdue_tasks_list.map((task) => (
                  <div
                    key={task.id}
                    className="flex items-center justify-between gap-3 py-2.5"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <button
                        type="button"
                        onClick={() => completeMutation.mutate(task.id)}
                        className="text-zinc-400 hover:text-zinc-900 cursor-pointer"
                        aria-label={`Complete ${task.title}`}
                      >
                        <Circle className="h-4 w-4" />
                      </button>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-zinc-900">
                          {task.title}
                        </p>
                        <p className="text-xs text-red-600">
                          Due {formatDateTime(task.due_at, data.timezone)}
                        </p>
                      </div>
                    </div>
                    <Badge variant={priorityVariant(task.priority)}>
                      {task.priority}
                    </Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <div>
                <CardTitle>Upcoming tasks</CardTitle>
              </div>
              <Link
                href="/tasks"
                className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-900"
              >
                All tasks <ArrowRight className="h-3 w-3" />
              </Link>
            </CardHeader>
            <CardContent>
              {data.upcoming_tasks.length === 0 ? (
                <EmptyState
                  icon={CheckCircle2}
                  title="No upcoming scheduled tasks"
                  description="Create a task with a due date or ask Nexa to schedule one for you."
                  className="py-8"
                />
              ) : (
                <div className="divide-y divide-zinc-100">
                  {data.upcoming_tasks.map((task) => (
                    <div
                      key={task.id}
                      className="flex items-center justify-between gap-3 py-3"
                    >
                      <div className="flex min-w-0 items-start gap-2.5">
                        <button
                          type="button"
                          onClick={() => completeMutation.mutate(task.id)}
                          className="mt-0.5 text-zinc-400 transition-colors hover:text-emerald-600 cursor-pointer"
                          aria-label={`Mark ${task.title} completed`}
                        >
                          <Circle className="h-4 w-4" />
                        </button>
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-zinc-900">
                            {task.title}
                          </p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
                            <span className="inline-flex items-center gap-1">
                              <Clock className="h-3 w-3 text-zinc-400" />
                              {formatDateTime(task.due_at, data.timezone)}
                            </span>
                            {task.next_reminder_at && (
                              <span className="inline-flex items-center gap-1 text-zinc-400">
                                <Bell className="h-3 w-3" />
                                Reminder {formatRelativeDate(task.next_reminder_at)}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                      <Badge variant={priorityVariant(task.priority)}>
                        {task.priority}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Recent Notes */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle>Recent notes</CardTitle>
              <Link
                href="/notes"
                className="inline-flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-900"
              >
                All notes <ArrowRight className="h-3 w-3" />
              </Link>
            </CardHeader>
            <CardContent>
              {data.recent_notes.length === 0 ? (
                <EmptyState
                  icon={StickyNote}
                  title="No notes yet"
                  description='Tell Nexa "Remember that..." or create a note manually.'
                  className="py-8"
                />
              ) : (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {data.recent_notes.map((note) => (
                    <Link
                      key={note.id}
                      href={`/notes?id=${note.id}`}
                      className="group rounded-lg border border-zinc-200/80 p-3 transition-colors hover:border-zinc-300 hover:bg-zinc-50/60"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="truncate text-sm font-medium text-zinc-900 group-hover:text-zinc-950">
                          {note.title}
                        </p>
                        {note.is_pinned && (
                          <Pin className="h-3 w-3 shrink-0 text-zinc-500" />
                        )}
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-zinc-500">
                        {note.summary || note.content}
                      </p>
                      <div className="mt-2 flex items-center justify-between text-[11px] text-zinc-400">
                        <span>{note.category || "General"}</span>
                        <span>{formatRelativeDate(note.updated_at)}</span>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Upcoming Reminders & Recent Assistant Conversations */}
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle>Upcoming reminders</CardTitle>
              <Link
                href="/notifications"
                className="text-xs font-medium text-zinc-500 hover:text-zinc-900"
              >
                History
              </Link>
            </CardHeader>
            <CardContent>
              {data.upcoming_reminders.length === 0 ? (
                <p className="py-4 text-xs text-zinc-500">
                  No scheduled reminders right now. Tasks with due dates automatically
                  schedule reminders {user?.default_reminder_minutes ?? 60}m before their
                  deadline.
                </p>
              ) : (
                <div className="space-y-3">
                  {data.upcoming_reminders.map((rem) => (
                    <div
                      key={rem.id}
                      className="rounded-lg border border-zinc-200/70 bg-zinc-50/50 p-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-xs font-medium text-zinc-900">
                          {rem.title}
                        </p>
                        <Badge variant="outline">Scheduled</Badge>
                      </div>
                      <p className="mt-1 text-[11px] text-zinc-500">
                        {formatDateTime(rem.scheduled_for, data.timezone)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle>Recent conversations</CardTitle>
              <Link
                href="/assistant"
                className="text-xs font-medium text-zinc-500 hover:text-zinc-900"
              >
                New chat
              </Link>
            </CardHeader>
            <CardContent>
              {data.recent_conversations.length === 0 ? (
                <p className="py-4 text-xs text-zinc-500">
                  Start a conversation with Nexa to see your recent assistant sessions here.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {data.recent_conversations.map((conv) => (
                    <Link
                      key={conv.id}
                      href={`/assistant?conversation=${conv.id}`}
                      className="flex items-start gap-2.5 rounded-lg p-2 transition-colors hover:bg-zinc-50"
                    >
                      <MessageSquare className="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-400" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-medium text-zinc-800">
                          {conv.title}
                        </p>
                        <p className="mt-0.5 text-[11px] text-zinc-400">
                          {formatRelativeDate(conv.last_message_at)} •{" "}
                          {conv.message_count} messages
                        </p>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function MetricCard({
  label,
  value,
  sublabel,
  highlight,
}: {
  label: string;
  value: number;
  sublabel: string;
  highlight?: "danger";
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <p className="text-xs font-medium text-zinc-500">{label}</p>
        <p
          className={`mt-1.5 text-2xl font-semibold tracking-tight ${
            highlight === "danger" ? "text-red-600" : "text-zinc-950"
          }`}
        >
          {value}
        </p>
        <p className="mt-1 text-[11px] text-zinc-400">{sublabel}</p>
      </CardContent>
    </Card>
  );
}
