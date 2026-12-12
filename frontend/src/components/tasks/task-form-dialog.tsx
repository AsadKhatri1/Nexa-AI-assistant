"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { taskFormSchema, type TaskFormValues } from "@/lib/validations";
import { tasksApi } from "@/services/nexa-api";
import type { Task } from "@/types";

interface TaskFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editingTask?: Task | null;
  defaultReminderMinutes?: number;
}

const REMINDER_PRESETS = [
  { label: "At task time", value: 0 },
  { label: "15 minutes before", value: 15 },
  { label: "30 minutes before", value: 30 },
  { label: "1 hour before (default)", value: 60 },
  { label: "2 hours before", value: 120 },
  { label: "1 day before", value: 1440 },
];

export function TaskFormDialog({
  open,
  onOpenChange,
  editingTask,
  defaultReminderMinutes = 60,
}: TaskFormDialogProps) {
  const queryClient = useQueryClient();

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<TaskFormValues>({
    resolver: zodResolver(taskFormSchema),
    defaultValues: {
      title: "",
      description: "",
      due_date: "",
      due_time: "",
      priority: "medium",
      status: "pending",
      recurrence_rule: "",
      reminder_enabled: true,
      reminder_offset_minutes: defaultReminderMinutes,
    },
  });

  useEffect(() => {
    if (!open) return;
    if (editingTask) {
      reset({
        title: editingTask.title,
        description: editingTask.description || "",
        due_date: editingTask.due_date || "",
        due_time: editingTask.due_time ? editingTask.due_time.slice(0, 5) : "",
        priority: editingTask.priority,
        status: editingTask.status,
        recurrence_rule: editingTask.recurrence_rule || "",
        reminder_enabled: editingTask.reminder_enabled,
        reminder_offset_minutes:
          editingTask.reminder_offset_minutes ?? defaultReminderMinutes,
      });
    } else {
      reset({
        title: "",
        description: "",
        due_date: "",
        due_time: "",
        priority: "medium",
        status: "pending",
        recurrence_rule: "",
        reminder_enabled: true,
        reminder_offset_minutes: defaultReminderMinutes,
      });
    }
  }, [open, editingTask, defaultReminderMinutes, reset]);

  const mutation = useMutation({
    mutationFn: async (values: TaskFormValues) => {
      const payload = {
        title: values.title,
        description: values.description || null,
        due_date: values.due_date || null,
        due_time: values.due_time || null,
        priority: values.priority,
        status: values.status,
        recurrence_rule: values.recurrence_rule || null,
        reminder_enabled: values.reminder_enabled,
        reminder_offset_minutes: values.reminder_offset_minutes,
      };
      if (editingTask) {
        return tasksApi.update(editingTask.id, {
          ...payload,
          clear_due_date: !values.due_date,
        });
      }
      return tasksApi.create(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success(editingTask ? "Task updated" : "Task created");
      onOpenChange(false);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not save task");
    },
  });

  const reminderEnabled = watch("reminder_enabled");

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{editingTask ? "Edit task" : "Create task"}</DialogTitle>
          <DialogDescription>
            {editingTask
              ? "Updating the deadline automatically replaces any scheduled reminder."
              : "Add a due date and time to automatically schedule a reminder."}
          </DialogDescription>
        </DialogHeader>

        <form
          onSubmit={handleSubmit((vals) => mutation.mutate(vals))}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="task-title">Title</Label>
            <Input
              id="task-title"
              placeholder="Submit Q4 strategy deck"
              {...register("title")}
            />
            {errors.title && (
              <p className="text-xs text-red-600">{errors.title.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="task-desc">Description</Label>
            <Textarea
              id="task-desc"
              placeholder="Add context, links, or checklist details..."
              rows={3}
              {...register("description")}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="task-due-date">Due date</Label>
              <Input id="task-due-date" type="date" {...register("due_date")} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="task-due-time">Due time</Label>
              <Input id="task-due-time" type="time" {...register("due_time")} />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="task-priority">Priority</Label>
              <select
                id="task-priority"
                className="flex h-9 w-full rounded-md border border-zinc-200 bg-white px-3 text-sm text-zinc-900 shadow-2xs focus:border-zinc-400 focus:outline-none"
                {...register("priority")}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="task-recurrence">Recurrence</Label>
              <select
                id="task-recurrence"
                className="flex h-9 w-full rounded-md border border-zinc-200 bg-white px-3 text-sm text-zinc-900 shadow-2xs focus:border-zinc-400 focus:outline-none"
                {...register("recurrence_rule")}
              >
                <option value="">One-time</option>
                <option value="daily">Daily</option>
                <option value="weekdays">Weekdays</option>
                <option value="weekly">Weekly</option>
                <option value="biweekly">Every 2 weeks</option>
                <option value="monthly">Monthly</option>
              </select>
            </div>
          </div>

          {editingTask && (
            <div className="space-y-1.5">
              <Label htmlFor="task-status">Status</Label>
              <select
                id="task-status"
                className="flex h-9 w-full rounded-md border border-zinc-200 bg-white px-3 text-sm text-zinc-900 shadow-2xs focus:border-zinc-400 focus:outline-none"
                {...register("status")}
              >
                <option value="pending">Pending</option>
                <option value="in_progress">In progress</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
          )}

          <div className="rounded-lg border border-zinc-200/80 bg-zinc-50/70 p-3 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-medium text-zinc-800">Task reminder</p>
                <p className="text-[11px] text-zinc-500">
                  Receive a reminder before this task is due
                </p>
              </div>
              <Switch
                checked={reminderEnabled}
                onCheckedChange={(checked) => setValue("reminder_enabled", checked)}
              />
            </div>

            {reminderEnabled && (
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="reminder-preset">Preset</Label>
                  <select
                    id="reminder-preset"
                    className="flex h-8 w-full rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-900 focus:border-zinc-400 focus:outline-none"
                    value={String(watch("reminder_offset_minutes") ?? 60)}
                    onChange={(e) =>
                      setValue("reminder_offset_minutes", Number(e.target.value))
                    }
                  >
                    {REMINDER_PRESETS.map((p) => (
                      <option key={p.value} value={p.value}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="reminder-custom">Custom (minutes before)</Label>
                  <Input
                    id="reminder-custom"
                    type="number"
                    min={0}
                    max={10080}
                    className="h-8 text-xs"
                    {...register("reminder_offset_minutes", {
                      valueAsNumber: true,
                    })}
                  />
                </div>
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {editingTask ? "Save changes" : "Create task"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
