"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Calendar,
  CheckCircle2,
  Circle,
  Pencil,
  Plus,
  Repeat,
  Search,
  Trash2,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { TaskFormDialog } from "@/components/tasks/task-form-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/hooks/use-auth";
import { cn, formatDateTime, formatRelativeDate } from "@/lib/utils";
import { tasksApi } from "@/services/nexa-api";
import type { Task, TaskPriority } from "@/types";

type TaskFilterTab = "all" | "pending" | "in_progress" | "completed" | "overdue" | "upcoming";

function TasksContent() {
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const { data: user } = useCurrentUser();

  const initialTab = (searchParams.get("filter") as TaskFilterTab) || "all";
  const [activeTab, setActiveTab] = useState<TaskFilterTab>(initialTab);
  const [priorityFilter, setPriorityFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("due_at");
  const [page, setPage] = useState(1);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);

  const queryParams = {
    status:
      activeTab === "pending" ||
      activeTab === "in_progress" ||
      activeTab === "completed"
        ? activeTab
        : undefined,
    overdue: activeTab === "overdue" ? true : undefined,
    upcoming: activeTab === "upcoming" ? true : undefined,
    priority: priorityFilter || undefined,
    search: search.trim() || undefined,
    sort_by: sortBy,
    sort_order: sortBy === "created_at" ? "desc" : "asc",
    page,
    page_size: 20,
  };

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", queryParams],
    queryFn: () => tasksApi.list(queryParams),
  });

  const completeMutation = useMutation<Task | { task: Task; next_occurrence: Task | null }, Error, Task>({
    mutationFn: async (task: Task) =>
      task.status === "completed"
        ? tasksApi.update(task.id, { status: "pending" })
        : tasksApi.complete(task.id),
    onSuccess: (res, task) => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      if (task.status === "completed") {
        toast.success("Task reopened");
      } else if ("next_occurrence" in res && res.next_occurrence) {
        toast.success("Completed! Next recurring task created.");
      } else {
        toast.success("Task completed");
      }
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => tasksApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success("Task deleted");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const tabs: Array<{ id: TaskFilterTab; label: string }> = [
    { id: "all", label: "All" },
    { id: "pending", label: "Pending" },
    { id: "in_progress", label: "In Progress" },
    { id: "upcoming", label: "Upcoming" },
    { id: "overdue", label: "Overdue" },
    { id: "completed", label: "Completed" },
  ];

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            My Tasks
          </h1>
          <p className="mt-0.5 text-xs text-zinc-500">
            Track deadlines, recurring schedules, and automatic reminders.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            setEditingTask(null);
            setDialogOpen(true);
          }}
        >
          <Plus className="h-3.5 w-3.5" />
          New Task
        </Button>
      </div>

      {/* Filters toolbar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-1 rounded-lg border border-zinc-200/80 bg-white p-1">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setActiveTab(tab.id);
                setPage(1);
              }}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer",
                activeTab === tab.id
                  ? "bg-zinc-900 text-white"
                  : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 sm:w-56 sm:flex-initial">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-400" />
            <Input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search tasks..."
              className="h-8 pl-8 text-xs"
            />
          </div>

          <select
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value);
              setPage(1);
            }}
            className="h-8 rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-700 focus:border-zinc-400 focus:outline-none"
            aria-label="Filter by priority"
          >
            <option value="">All priorities</option>
            <option value="urgent">Urgent</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="h-8 rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-700 focus:border-zinc-400 focus:outline-none"
            aria-label="Sort tasks"
          >
            <option value="due_at">Sort: Due date</option>
            <option value="priority">Sort: Priority</option>
            <option value="created_at">Sort: Newest</option>
            <option value="title">Sort: Title</option>
          </select>
        </div>
      </div>

      {/* Task List */}
      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="No tasks match this view"
          description="Create a task manually or tell Nexa Assistant what you need to get done."
          action={
            <Button
              size="sm"
              onClick={() => {
                setEditingTask(null);
                setDialogOpen(true);
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              Create task
            </Button>
          }
        />
      ) : (
        <Card className="divide-y divide-zinc-100 overflow-hidden">
          {data.items.map((task) => {
            const isDone = task.status === "completed";
            return (
              <div
                key={task.id}
                className="group flex flex-col gap-2 px-4 py-3.5 transition-colors hover:bg-zinc-50/70 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3">
                  <button
                    type="button"
                    onClick={() => completeMutation.mutate(task)}
                    className={cn(
                      "mt-0.5 shrink-0 transition-colors cursor-pointer",
                      isDone
                        ? "text-emerald-600"
                        : "text-zinc-300 hover:text-zinc-700"
                    )}
                    aria-label={isDone ? "Reopen task" : "Complete task"}
                  >
                    {isDone ? (
                      <CheckCircle2 className="h-4.5 w-4.5" />
                    ) : (
                      <Circle className="h-4.5 w-4.5" />
                    )}
                  </button>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p
                        className={cn(
                          "text-sm font-medium",
                          isDone
                            ? "text-zinc-400 line-through"
                            : "text-zinc-900"
                        )}
                      >
                        {task.title}
                      </p>
                      {task.is_overdue && (
                        <Badge variant="urgent">Overdue</Badge>
                      )}
                      {task.recurrence_rule && (
                        <Badge variant="outline">
                          <Repeat className="h-2.5 w-2.5" />
                          {task.recurrence_rule}
                        </Badge>
                      )}
                    </div>

                    {task.description && (
                      <p className="mt-0.5 line-clamp-1 text-xs text-zinc-500">
                        {task.description}
                      </p>
                    )}

                    <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px] text-zinc-500">
                      {task.due_at && (
                        <span
                          className={cn(
                            "inline-flex items-center gap-1",
                            task.is_overdue && "font-medium text-red-600"
                          )}
                        >
                          <Calendar className="h-3 w-3" />
                          {formatDateTime(task.due_at, user?.timezone)}
                        </span>
                      )}
                      {task.next_reminder_at && !isDone && (
                        <span className="inline-flex items-center gap-1 text-zinc-400">
                          <Bell className="h-3 w-3" />
                          Reminder {formatRelativeDate(task.next_reminder_at)}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2 pl-7 sm:pl-0">
                  <Badge variant={task.priority as TaskPriority}>
                    {task.priority}
                  </Badge>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => {
                      setEditingTask(task);
                      setDialogOpen(true);
                    }}
                    aria-label="Edit task"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    className="text-zinc-400 hover:bg-red-50 hover:text-red-600"
                    onClick={() => deleteMutation.mutate(task.id)}
                    aria-label="Delete task"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            );
          })}
        </Card>
      )}

      {/* Pagination */}
      {data && data.total_pages > 1 && (
        <div className="flex items-center justify-between text-xs text-zinc-500">
          <span>
            Showing page {data.page} of {data.total_pages} ({data.total} tasks)
          </span>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      <TaskFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editingTask={editingTask}
        defaultReminderMinutes={user?.default_reminder_minutes}
      />
    </div>
  );
}

export default function TasksPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-lg" />}>
      <TasksContent />
    </Suspense>
  );
}
