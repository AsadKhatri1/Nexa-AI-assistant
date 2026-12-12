"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  PanelLeft,
  Plus,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ToolExecutionList } from "@/components/assistant/tool-execution-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useVoiceInput } from "@/hooks/use-voice-input";
import { streamAssistantChat } from "@/lib/api";
import { cn, formatRelativeDate } from "@/lib/utils";
import { assistantApi } from "@/services/nexa-api";
import { useUIStore } from "@/stores/ui-store";
import type { ChatMessage, ToolExecutionSummary } from "@/types";

const EXAMPLE_PROMPTS = [
  "Remind me to submit my assignment tomorrow at 4 PM.",
  "Remember that the client prefers communication through email.",
  "Tomorrow I have a meeting at 3 PM, and remember the client wants the proposal in PDF.",
  "What do I have scheduled for this week?",
];

interface LiveTool {
  tool_call_id: string;
  name: string;
  status: "running" | "done";
  success?: boolean;
  result?: Record<string, unknown>;
  error?: string | null;
}

function AssistantWorkspace() {
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const pendingPrompt = useUIStore((s) => s.pendingAssistantPrompt);
  const setPendingAssistantPrompt = useUIStore((s) => s.setPendingAssistantPrompt);

  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    searchParams.get("conversation")
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [liveTools, setLiveTools] = useState<LiveTool[]>([]);
  const [showHistoryMobile, setShowHistoryMobile] = useState(false);

  const scrollEndRef = useRef<HTMLDivElement | null>(null);
  const pendingPromptConsumed = useRef(false);

  const { data: conversations, isLoading: convsLoading } = useQuery({
    queryKey: ["assistant", "conversations"],
    queryFn: assistantApi.listConversations,
  });

  const { data: conversationDetail, isFetching: detailLoading } = useQuery({
    queryKey: ["assistant", "conversation", activeConversationId],
    queryFn: () => assistantApi.getConversation(activeConversationId!),
    enabled: Boolean(activeConversationId) && !isStreaming,
  });

  useEffect(() => {
    if (conversationDetail && !isStreaming) {
      setMessages(conversationDetail.messages);
    }
  }, [conversationDetail, isStreaming]);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingText, liveTools]);

  const deleteConvMutation = useMutation({
    mutationFn: assistantApi.deleteConversation,
    onSuccess: (_, deletedId) => {
      queryClient.invalidateQueries({ queryKey: ["assistant", "conversations"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      if (activeConversationId === deletedId) {
        setActiveConversationId(null);
        setMessages([]);
      }
      toast.success("Conversation deleted");
    },
    onError: (err: Error) => toast.error(err.message),
  });

  const handleTranscript = useCallback((transcript: string) => {
    setInput((prev) => (prev ? `${prev.trim()} ${transcript}` : transcript));
    toast.info("Speech transcribed — review or edit before sending.");
  }, []);

  const voice = useVoiceInput(handleTranscript);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || isStreaming) return;

      const optimisticUser: ChatMessage = {
        id: `temp-user-${Date.now()}`,
        conversation_id: activeConversationId || "pending",
        role: "user",
        content: trimmed,
        created_at: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, optimisticUser]);
      setInput("");
      setIsStreaming(true);
      setStreamingText("");
      setLiveTools([]);

      let resolvedConvId = activeConversationId;
      let accumulatedTools: ToolExecutionSummary[] = [];

      try {
        await streamAssistantChat(
          { message: trimmed, conversation_id: activeConversationId },
          {
            onConversation: (ev) => {
              resolvedConvId = ev.conversation_id;
              setActiveConversationId(ev.conversation_id);
            },
            onToolStart: (ev) => {
              setLiveTools((prev) => [
                ...prev,
                {
                  tool_call_id: ev.tool_call_id,
                  name: ev.name,
                  status: "running",
                },
              ]);
            },
            onToolResult: (ev) => {
              const summary: ToolExecutionSummary = {
                tool_call_id: ev.tool_call_id,
                name: ev.name,
                arguments: ev.arguments,
                success: ev.success,
                result: ev.result,
                error: ev.error,
              };
              accumulatedTools = [...accumulatedTools, summary];
              setLiveTools((prev) =>
                prev.map((item) =>
                  item.tool_call_id === ev.tool_call_id
                    ? {
                        ...item,
                        status: "done",
                        success: ev.success,
                        result: ev.result,
                        error: ev.error,
                      }
                    : item
                )
              );
            },
            onToken: (delta) => {
              setStreamingText((prev) => prev + delta);
            },
            onDone: (ev) => {
              const assistantMsg = ev.assistant_message as ChatMessage;
              setMessages((prev) => [...prev, assistantMsg]);
              setStreamingText("");
              setLiveTools([]);

              queryClient.invalidateQueries({
                queryKey: ["assistant", "conversations"],
              });
              if (resolvedConvId) {
                queryClient.invalidateQueries({
                  queryKey: ["assistant", "conversation", resolvedConvId],
                });
              }
              if (accumulatedTools.length > 0) {
                queryClient.invalidateQueries({ queryKey: ["tasks"] });
                queryClient.invalidateQueries({ queryKey: ["notes"] });
                queryClient.invalidateQueries({ queryKey: ["dashboard"] });
                queryClient.invalidateQueries({ queryKey: ["notifications"] });
              }
            },
            onError: (detail) => {
              toast.error(detail);
              setMessages((prev) => [
                ...prev,
                {
                  id: `err-${Date.now()}`,
                  conversation_id: resolvedConvId || "pending",
                  role: "assistant",
                  content: `I couldn't complete that request: ${detail}`,
                  created_at: new Date().toISOString(),
                },
              ]);
              setStreamingText("");
              setLiveTools([]);
            },
          }
        );
      } catch (err) {
        toast.error(
          err instanceof Error ? err.message : "Failed to communicate with Nexa"
        );
      } finally {
        setIsStreaming(false);
      }
    },
    [activeConversationId, isStreaming, queryClient]
  );

  // Auto-submit prompt passed from Dashboard quick entry point
  useEffect(() => {
    if (pendingPrompt && !pendingPromptConsumed.current) {
      pendingPromptConsumed.current = true;
      const toSend = pendingPrompt;
      setPendingAssistantPrompt(null);
      setActiveConversationId(null);
      setMessages([]);
      void sendMessage(toSend);
    }
  }, [pendingPrompt, setPendingAssistantPrompt, sendMessage]);

  const startNewConversation = () => {
    setActiveConversationId(null);
    setMessages([]);
    setStreamingText("");
    setLiveTools([]);
    setShowHistoryMobile(false);
  };

  return (
    <div className="flex h-[calc(100vh-7.5rem)] overflow-hidden rounded-xl border border-zinc-200/90 bg-white shadow-[0_1px_3px_rgba(16,24,40,0.03)]">
      {/* Conversation History Sidebar */}
      <aside
        className={cn(
          "flex w-64 shrink-0 flex-col border-r border-zinc-200/80 bg-zinc-50/50",
          showHistoryMobile ? "fixed inset-y-14 left-0 z-40 bg-white shadow-xl lg:static lg:shadow-none" : "hidden lg:flex"
        )}
      >
        <div className="flex items-center justify-between border-b border-zinc-200/80 p-3">
          <span className="text-xs font-semibold text-zinc-700">Conversations</span>
          <Button
            size="sm"
            variant="outline"
            className="h-7 px-2 text-xs"
            onClick={startNewConversation}
          >
            <Plus className="h-3.5 w-3.5" />
            New
          </Button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
          {convsLoading ? (
            <div className="space-y-2 p-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-11 w-full" />
              ))}
            </div>
          ) : !conversations || conversations.length === 0 ? (
            <p className="px-2 py-8 text-center text-xs text-zinc-400">
              No past conversations yet.
            </p>
          ) : (
            conversations.map((conv) => {
              const selected = activeConversationId === conv.id;
              return (
                <div
                  key={conv.id}
                  className={cn(
                    "group flex items-center justify-between gap-1 rounded-md px-2.5 py-2 transition-colors",
                    selected
                      ? "bg-white text-zinc-950 shadow-2xs border border-zinc-200/80"
                      : "text-zinc-600 hover:bg-zinc-100/80"
                  )}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveConversationId(conv.id);
                      setShowHistoryMobile(false);
                    }}
                    className="min-w-0 flex-1 text-left cursor-pointer"
                  >
                    <p className="truncate text-xs font-medium">{conv.title}</p>
                    <p className="mt-0.5 text-[10px] text-zinc-400">
                      {formatRelativeDate(conv.last_message_at)}
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteConvMutation.mutate(conv.id)}
                    title="Delete conversation"
                    className="opacity-0 group-hover:opacity-100 rounded p-1 text-zinc-400 hover:bg-red-50 hover:text-red-600 transition-opacity cursor-pointer"
                    aria-label="Delete conversation"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Chat Panel */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Chat Header */}
        <div className="flex items-center justify-between border-b border-zinc-200/80 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <Button
              variant="ghost"
              size="icon-sm"
              className="lg:hidden"
              onClick={() => setShowHistoryMobile((v) => !v)}
              aria-label="Toggle conversations"
            >
              <PanelLeft className="h-4 w-4" />
            </Button>
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-zinc-900 text-white">
              <Sparkles className="h-3.5 w-3.5" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-zinc-900">Nexa Assistant</h1>
              <p className="text-[11px] text-zinc-500">
                Natural-language tasks, notes, and reminders
              </p>
            </div>
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={startNewConversation}
            className="text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            New chat
          </Button>
        </div>

        {/* Message Stream */}
        <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
          {detailLoading ? (
            <div className="mx-auto max-w-2xl space-y-4">
              <Skeleton className="h-14 w-3/4 ml-auto" />
              <Skeleton className="h-24 w-4/5" />
            </div>
          ) : messages.length === 0 && !isStreaming ? (
            <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center text-center">
              <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-800">
                <MessageSquare className="h-5 w-5" />
              </div>
              <h2 className="text-base font-semibold text-zinc-900">
                How can I help you stay organized?
              </h2>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-500">
                Speak or type naturally. I can schedule tasks with automatic reminders,
                reschedule deadlines, save personal notes, and summarize your schedule.
              </p>

              <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
                {EXAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="rounded-lg border border-zinc-200/90 bg-white p-3 text-left text-xs leading-relaxed text-zinc-700 transition-colors hover:border-zinc-300 hover:bg-zinc-50 cursor-pointer"
                  >
                    &ldquo;{prompt}&rdquo;
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-2xl space-y-5">
              {messages.map((msg) => {
                const isUser = msg.role === "user";
                return (
                  <div
                    key={msg.id}
                    className={cn("flex flex-col", isUser ? "items-end" : "items-start")}
                  >
                    {!isUser && msg.tool_results && msg.tool_results.length > 0 && (
                      <div className="w-full max-w-[90%]">
                        <ToolExecutionList tools={msg.tool_results} />
                      </div>
                    )}
                    <div
                      className={cn(
                        "max-w-[85%] rounded-xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap",
                        isUser
                          ? "bg-zinc-900 text-white"
                          : "border border-zinc-200/90 bg-white text-zinc-800 shadow-2xs"
                      )}
                    >
                      {msg.content}
                    </div>
                  </div>
                );
              })}

              {/* Streaming assistant turn */}
              {isStreaming && (
                <div className="flex flex-col items-start">
                  {liveTools.length > 0 && (
                    <div className="w-full max-w-[90%]">
                      <ToolExecutionList tools={liveTools} />
                    </div>
                  )}
                  <div className="max-w-[85%] rounded-xl border border-zinc-200/90 bg-white px-4 py-2.5 text-sm leading-relaxed text-zinc-800 shadow-2xs whitespace-pre-wrap">
                    {streamingText || (
                      <span className="inline-flex items-center gap-2 text-xs text-zinc-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        {liveTools.some((t) => t.status === "running")
                          ? "Executing tool..."
                          : "Nexa is thinking..."}
                      </span>
                    )}
                  </div>
                </div>
              )}
              <div ref={scrollEndRef} />
            </div>
          )}
        </div>

        {/* Voice status & error alerts */}
        {(voice.isListening || voice.isTranscribing || voice.error) && (
          <div className="border-t border-zinc-200/80 bg-zinc-50 px-4 py-2">
            <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 text-xs">
              {voice.isListening && (
                <div className="flex items-center gap-2 text-zinc-700">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />
                  <span className="font-medium">Listening...</span>
                  {voice.interimTranscript && (
                    <span className="truncate text-zinc-500 italic">
                      &ldquo;{voice.interimTranscript}&rdquo;
                    </span>
                  )}
                </div>
              )}
              {voice.isTranscribing && (
                <div className="flex items-center gap-2 text-zinc-600">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Transcribing audio...</span>
                </div>
              )}
              {voice.error && (
                <div className="flex items-center gap-2 text-red-600">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{voice.error}</span>
                </div>
              )}
              {voice.isListening ? (
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs"
                  onClick={voice.stopListening}
                >
                  Stop & review
                </Button>
              ) : voice.error ? (
                <button
                  type="button"
                  onClick={voice.clearError}
                  className="text-zinc-400 hover:text-zinc-700 cursor-pointer"
                >
                  Dismiss
                </button>
              ) : null}
            </div>
          </div>
        )}

        {/* Composer */}
        <div className="border-t border-zinc-200/80 bg-white p-3 sm:p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendMessage(input);
            }}
            className="mx-auto flex max-w-2xl items-end gap-2"
          >
            <Button
              type="button"
              variant={voice.isListening ? "destructive" : "outline"}
              size="icon"
              onClick={() =>
                voice.isListening
                  ? voice.stopListening()
                  : void voice.startListening()
              }
              disabled={isStreaming || voice.isTranscribing}
              title={
                voice.isSupported
                  ? voice.isListening
                    ? "Stop recording"
                    : "Voice input"
                  : "Voice input unavailable in this browser"
              }
              aria-label={voice.isListening ? "Stop voice input" : "Start voice input"}
            >
              {voice.isListening ? (
                <MicOff className="h-4 w-4" />
              ) : (
                <Mic className="h-4 w-4" />
              )}
            </Button>

            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void sendMessage(input);
                }
              }}
              placeholder="Message Nexa... (Enter to send, Shift+Enter for new line)"
              disabled={isStreaming}
              className="max-h-36 min-h-[38px] flex-1 resize-none rounded-lg border border-zinc-200 bg-zinc-50/70 px-3.5 py-2 text-sm text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:bg-white focus:outline-none"
            />

            <Button
              type="submit"
              size="icon"
              disabled={!input.trim() || isStreaming}
              aria-label="Send message"
            >
              {isStreaming ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4">
          <Skeleton className="h-[75vh] w-full rounded-xl" />
        </div>
      }
    >
      <AssistantWorkspace />
    </Suspense>
  );
}
