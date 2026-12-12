"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  StickyNote,
  Tag,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { NoteFormDialog } from "@/components/notes/note-form-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatRelativeDate } from "@/lib/utils";
import { notesApi } from "@/services/nexa-api";
import type { Note } from "@/types";

export default function NotesPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [tagFilter, setTagFilter] = useState("");
  const [pinnedOnly, setPinnedOnly] = useState(false);

  const [formOpen, setFormOpen] = useState(false);
  const [editingNote, setEditingNote] = useState<Note | null>(null);
  const [viewingNote, setViewingNote] = useState<Note | null>(null);

  const queryParams = {
    search: search.trim() || undefined,
    category: categoryFilter || undefined,
    tag: tagFilter || undefined,
    pinned_only: pinnedOnly || undefined,
    page: 1,
    page_size: 50,
  };

  const { data, isLoading } = useQuery({
    queryKey: ["notes", queryParams],
    queryFn: () => notesApi.list(queryParams),
  });

  const pinMutation = useMutation({
    mutationFn: (note: Note) =>
      notesApi.update(note.id, { is_pinned: !note.is_pinned }),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["notes"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      if (viewingNote?.id === updated.id) setViewingNote(updated);
      toast.success(updated.is_pinned ? "Note pinned" : "Note unpinned");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => notesApi.delete(id),
    onSuccess: (_, id) => {
      queryClient.invalidateQueries({ queryKey: ["notes"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      if (viewingNote?.id === id) setViewingNote(null);
      toast.success("Note deleted");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const allCategories = Array.from(
    new Set(
      (data?.items || [])
        .map((n) => n.category)
        .filter((c): c is string => Boolean(c))
    )
  ).sort();

  const allTags = Array.from(
    new Set((data?.items || []).flatMap((n) => n.tags || []))
  ).sort();

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-950">
            My Notes
          </h1>
          <p className="mt-0.5 text-xs text-zinc-500">
            Personal knowledge base captured manually or via Nexa Assistant.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            setEditingNote(null);
            setFormOpen(true);
          }}
        >
          <Plus className="h-3.5 w-3.5" />
          New Note
        </Button>
      </div>

      {/* Search & Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Full-text search across titles, content, and summaries..."
            className="pl-9"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="h-9 rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-700 focus:border-zinc-400 focus:outline-none"
            aria-label="Filter by category"
          >
            <option value="">All categories</option>
            {allCategories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            value={tagFilter}
            onChange={(e) => setTagFilter(e.target.value)}
            className="h-9 rounded-md border border-zinc-200 bg-white px-2.5 text-xs text-zinc-700 focus:border-zinc-400 focus:outline-none"
            aria-label="Filter by tag"
          >
            <option value="">All tags</option>
            {allTags.map((t) => (
              <option key={t} value={t}>
                #{t}
              </option>
            ))}
          </select>

          <Button
            size="sm"
            variant={pinnedOnly ? "default" : "outline"}
            onClick={() => setPinnedOnly((v) => !v)}
            className="h-9"
          >
            <Pin className="h-3.5 w-3.5" />
            Pinned
          </Button>
        </div>
      </div>

      {/* Notes Grid */}
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-44 rounded-lg" />
          ))}
        </div>
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          icon={StickyNote}
          title="No notes found"
          description='Create a note manually or tell Nexa "Remember that..." to save important details.'
          action={
            <Button
              size="sm"
              onClick={() => {
                setEditingNote(null);
                setFormOpen(true);
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              Create note
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((note) => (
            <Card
              key={note.id}
              className={cn(
                "group flex flex-col justify-between transition-colors hover:border-zinc-300",
                note.is_pinned && "border-zinc-300 bg-zinc-50/30"
              )}
            >
              <CardContent className="flex flex-1 flex-col p-4">
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setViewingNote(note)}
                    className="min-w-0 flex-1 text-left cursor-pointer"
                  >
                    <h3 className="truncate text-sm font-semibold text-zinc-900 group-hover:text-zinc-950">
                      {note.title}
                    </h3>
                  </button>
                  <button
                    type="button"
                    onClick={() => pinMutation.mutate(note)}
                    title={note.is_pinned ? "Unpin note" : "Pin note"}
                    className={cn(
                      "rounded p-1 transition-colors cursor-pointer",
                      note.is_pinned
                        ? "text-zinc-900 hover:bg-zinc-200/70"
                        : "text-zinc-300 hover:bg-zinc-100 hover:text-zinc-600"
                    )}
                    aria-label={note.is_pinned ? "Unpin note" : "Pin note"}
                  >
                    <Pin className="h-3.5 w-3.5" />
                  </button>
                </div>

                <button
                  type="button"
                  onClick={() => setViewingNote(note)}
                  className="mt-2 flex-1 text-left cursor-pointer"
                >
                  {note.summary && (
                    <p className="mb-1.5 text-xs font-medium text-zinc-600 line-clamp-1">
                      {note.summary}
                    </p>
                  )}
                  <p className="line-clamp-4 whitespace-pre-wrap text-xs leading-relaxed text-zinc-500">
                    {note.content}
                  </p>
                </button>

                <div className="mt-4 flex flex-wrap items-center gap-1.5">
                  {note.category && (
                    <Badge variant="default">{note.category}</Badge>
                  )}
                  {note.tags.slice(0, 3).map((tag) => (
                    <Badge key={tag} variant="outline">
                      <Tag className="h-2.5 w-2.5" />
                      {tag}
                    </Badge>
                  ))}
                  {note.tags.length > 3 && (
                    <span className="text-[10px] text-zinc-400">
                      +{note.tags.length - 3}
                    </span>
                  )}
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-zinc-100 pt-2.5 text-[11px] text-zinc-400">
                  <span>Updated {formatRelativeDate(note.updated_at)}</span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingNote(note);
                        setFormOpen(true);
                      }}
                      className="rounded p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 cursor-pointer"
                      aria-label="Edit note"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(note.id)}
                      className="rounded p-1 text-zinc-400 hover:bg-red-50 hover:text-red-600 cursor-pointer"
                      aria-label="Delete note"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Note Details Reader Dialog */}
      <Dialog
        open={Boolean(viewingNote)}
        onOpenChange={(open) => !open && setViewingNote(null)}
      >
        <DialogContent className="max-w-xl">
          {viewingNote && (
            <>
              <DialogHeader>
                <div className="flex items-center gap-2 pr-8">
                  <DialogTitle>{viewingNote.title}</DialogTitle>
                  {viewingNote.is_pinned && <Badge variant="default">Pinned</Badge>}
                </div>
                <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-zinc-500">
                  {viewingNote.category && (
                    <Badge variant="outline">{viewingNote.category}</Badge>
                  )}
                  <span>Updated {formatRelativeDate(viewingNote.updated_at)}</span>
                </div>
              </DialogHeader>

              {viewingNote.summary && (
                <div className="rounded-lg border border-zinc-200/80 bg-zinc-50 px-3.5 py-2.5 text-xs text-zinc-700">
                  <span className="font-semibold text-zinc-900">Summary: </span>
                  {viewingNote.summary}
                </div>
              )}

              <div className="max-h-[45vh] overflow-y-auto whitespace-pre-wrap text-sm leading-relaxed text-zinc-800">
                {viewingNote.content}
              </div>

              {viewingNote.tags.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-2">
                  {viewingNote.tags.map((t) => (
                    <Badge key={t} variant="outline">
                      #{t}
                    </Badge>
                  ))}
                </div>
              )}

              <div className="flex items-center justify-between border-t border-zinc-100 pt-3">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => pinMutation.mutate(viewingNote)}
                >
                  {viewingNote.is_pinned ? (
                    <>
                      <PinOff className="h-3.5 w-3.5" /> Unpin
                    </>
                  ) : (
                    <>
                      <Pin className="h-3.5 w-3.5" /> Pin
                    </>
                  )}
                </Button>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      const target = viewingNote;
                      setViewingNote(null);
                      setEditingNote(target);
                      setFormOpen(true);
                    }}
                  >
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => deleteMutation.mutate(viewingNote.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </Button>
                </div>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>

      <NoteFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editingNote={editingNote}
      />
    </div>
  );
}
