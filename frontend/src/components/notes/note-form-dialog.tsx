"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, ShieldAlert } from "lucide-react";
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
import { noteFormSchema, type NoteFormValues } from "@/lib/validations";
import { notesApi } from "@/services/nexa-api";
import type { Note } from "@/types";

interface NoteFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editingNote?: Note | null;
}

export function NoteFormDialog({
  open,
  onOpenChange,
  editingNote,
}: NoteFormDialogProps) {
  const queryClient = useQueryClient();

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<NoteFormValues>({
    resolver: zodResolver(noteFormSchema),
    defaultValues: {
      title: "",
      content: "",
      summary: "",
      category: "",
      tagsInput: "",
      is_pinned: false,
    },
  });

  useEffect(() => {
    if (!open) return;
    if (editingNote) {
      reset({
        title: editingNote.title,
        content: editingNote.content,
        summary: editingNote.summary || "",
        category: editingNote.category || "",
        tagsInput: editingNote.tags.join(", "),
        is_pinned: editingNote.is_pinned,
      });
    } else {
      reset({
        title: "",
        content: "",
        summary: "",
        category: "",
        tagsInput: "",
        is_pinned: false,
      });
    }
  }, [open, editingNote, reset]);

  const mutation = useMutation({
    mutationFn: async (values: NoteFormValues) => {
      const tags = (values.tagsInput || "")
        .split(",")
        .map((t) => t.trim().toLowerCase())
        .filter(Boolean);
      const payload = {
        title: values.title,
        content: values.content,
        summary: values.summary || null,
        category: values.category || null,
        tags,
        is_pinned: values.is_pinned,
      };
      if (editingNote) {
        return notesApi.update(editingNote.id, payload);
      }
      return notesApi.create(payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notes"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(editingNote ? "Note updated" : "Note saved");
      onOpenChange(false);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not save note");
    },
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{editingNote ? "Edit note" : "New note"}</DialogTitle>
          <DialogDescription>
            Capture preferences, meeting notes, or reference knowledge.
          </DialogDescription>
        </DialogHeader>

        <form
          onSubmit={handleSubmit((vals) => mutation.mutate(vals))}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <Label htmlFor="note-title">Title</Label>
            <Input
              id="note-title"
              placeholder="Client communication preferences"
              {...register("title")}
            />
            {errors.title && (
              <p className="text-xs text-red-600">{errors.title.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="note-content">Content</Label>
            <Textarea
              id="note-content"
              rows={5}
              placeholder="Write your note here..."
              {...register("content")}
            />
            {errors.content && (
              <p className="text-xs text-red-600">{errors.content.message}</p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="note-category">Category</Label>
              <Input
                id="note-category"
                placeholder="Work, Client, Personal"
                {...register("category")}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="note-tags">Tags (comma-separated)</Label>
              <Input
                id="note-tags"
                placeholder="email, proposal, q4"
                {...register("tagsInput")}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="note-summary">Summary (optional)</Label>
            <Input
              id="note-summary"
              placeholder="Brief one-line takeaway"
              {...register("summary")}
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-zinc-200/80 bg-zinc-50/70 px-3 py-2.5">
            <div>
              <p className="text-xs font-medium text-zinc-800">Pin note</p>
              <p className="text-[11px] text-zinc-500">
                Keep important notes at the top of your library
              </p>
            </div>
            <Switch
              checked={watch("is_pinned")}
              onCheckedChange={(checked) => setValue("is_pinned", checked)}
            />
          </div>

          <div className="flex items-center gap-2 rounded-md bg-zinc-50 px-3 py-2 text-[11px] text-zinc-500 border border-zinc-200/60">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
            <span>
              Do not store passwords, API keys, or private credentials in notes.
            </span>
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
              {editingNote ? "Save changes" : "Save note"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
