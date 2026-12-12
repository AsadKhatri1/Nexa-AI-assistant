"use client";

import {
  AlertCircle,
  CheckCircle2,
  CheckSquare,
  Clock,
  Loader2,
  StickyNote,
  Wrench,
} from "lucide-react";
import Link from "next/link";

import type { ToolExecutionSummary } from "@/types";

const TOOL_LABELS: Record<string, string> = {
  create_task: "Created task",
  get_tasks: "Checked tasks",
  get_task_by_id: "Loaded task details",
  update_task: "Updated task",
  complete_task: "Completed task",
  delete_task: "Deleted task",
  reschedule_task: "Rescheduled task",
  get_upcoming_tasks: "Checked upcoming schedule",
  create_note: "Saved note",
  get_notes: "Listed notes",
  search_notes: "Searched notes",
  update_note: "Updated note",
  delete_note: "Deleted note",
  get_current_datetime: "Checked current time",
  get_user_preferences: "Checked preferences",
};

interface ActiveToolItem {
  tool_call_id: string;
  name: string;
  status: "running" | "done";
  success?: boolean;
  result?: Record<string, unknown>;
  error?: string | null;
}

export function ToolExecutionList({
  tools,
}: {
  tools: Array<ToolExecutionSummary | ActiveToolItem>;
}) {
  if (!tools || tools.length === 0) return null;

  return (
    <div className="mb-2.5 flex flex-col gap-1.5">
      {tools.map((tool) => {
        const isRunning = "status" in tool && tool.status === "running";
        const success = isRunning ? true : Boolean(tool.success);
        const result = tool.result || {};
        const taskObj = result.task as Record<string, unknown> | undefined;
        const noteObj = result.note as Record<string, unknown> | undefined;
        const label = isRunning
          ? `Running ${tool.name.replace(/_/g, " ")}...`
          : TOOL_LABELS[tool.name] || tool.name;

        return (
          <div
            key={tool.tool_call_id}
            className="rounded-lg border border-zinc-200/90 bg-zinc-50/80 px-3 py-2 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-medium text-zinc-700">
                {isRunning ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-zinc-500" />
                ) : success ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5 text-red-600" />
                )}
                <span>{label}</span>
              </div>
              <span className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-zinc-500 border border-zinc-200/70">
                <Wrench className="h-2.5 w-2.5" />
                {tool.name}
              </span>
            </div>

            {!isRunning && !success && tool.error && (
              <p className="mt-1 text-[11px] text-red-600">{tool.error}</p>
            )}

            {taskObj && (
              <div className="mt-1.5 flex items-center justify-between gap-2 rounded-md border border-zinc-200/70 bg-white px-2.5 py-1.5">
                <div className="flex min-w-0 items-center gap-2">
                  <CheckSquare className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  <div className="min-w-0">
                    <p className="truncate font-medium text-zinc-900">
                      {String(taskObj.title || "")}
                    </p>
                    {Boolean(taskObj.due_local) && (
                      <p className="flex items-center gap-1 text-[11px] text-zinc-500">
                        <Clock className="h-3 w-3" />
                        {String(taskObj.due_local)}
                        {taskObj.reminder_local
                          ? ` • Reminder: ${String(taskObj.reminder_local)}`
                          : ""}
                      </p>
                    )}
                  </div>
                </div>
                <Link
                  href="/tasks"
                  className="shrink-0 text-[11px] font-medium text-zinc-600 hover:text-zinc-950"
                >
                  View
                </Link>
              </div>
            )}

            {noteObj && (
              <div className="mt-1.5 flex items-center justify-between gap-2 rounded-md border border-zinc-200/70 bg-white px-2.5 py-1.5">
                <div className="flex min-w-0 items-center gap-2">
                  <StickyNote className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  <div className="min-w-0">
                    <p className="truncate font-medium text-zinc-900">
                      {String(noteObj.title || "")}
                    </p>
                    <p className="truncate text-[11px] text-zinc-500">
                      {String(noteObj.summary || noteObj.content || "")}
                    </p>
                  </div>
                </div>
                <Link
                  href="/notes"
                  className="shrink-0 text-[11px] font-medium text-zinc-600 hover:text-zinc-950"
                >
                  View
                </Link>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
