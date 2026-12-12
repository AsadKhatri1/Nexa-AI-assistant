"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  CalendarDays,
  CheckSquare,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Plus,
  Settings,
  Sparkles,
  StickyNote,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { NoteFormDialog } from "@/components/notes/note-form-dialog";
import { TaskFormDialog } from "@/components/tasks/task-form-dialog";
import { Button } from "@/components/ui/button";
import { useCurrentUser, useLogout } from "@/hooks/use-auth";
import { getAccessToken } from "@/lib/auth";
import { cn, getInitials } from "@/lib/utils";
import { notificationsApi } from "@/services/nexa-api";
import { useUIStore } from "@/stores/ui-store";

const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: LayoutDashboard },
  { href: "/assistant", label: "AI Assistant", icon: Sparkles },
  { href: "/tasks", label: "My Tasks", icon: CheckSquare },
  { href: "/notes", label: "My Notes", icon: StickyNote },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { data: user, isLoading, isError } = useCurrentUser();
  const logout = useLogout();

  const {
    mobileNavOpen,
    setMobileNavOpen,
    quickTaskOpen,
    setQuickTaskOpen,
    quickNoteOpen,
    setQuickNoteOpen,
  } = useUIStore();

  const { data: notifData } = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: () => notificationsApi.list({ page: 1, page_size: 1 }),
    enabled: Boolean(user),
    refetchInterval: 30_000,
  });

  useEffect(() => {
    const token = getAccessToken();
    if (!token || isError) {
      router.replace("/login");
    }
  }, [isError, router]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [pathname, setMobileNavOpen]);

  const todayFormatted = new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
    timeZone: user?.timezone || undefined,
  }).format(new Date());

  if (isLoading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#fafafa]">
        <div className="flex items-center gap-2.5 text-sm text-zinc-500">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" />
          <span>Loading your workspace...</span>
        </div>
      </div>
    );
  }

  const unreadCount = notifData?.unread_count ?? 0;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white">
      {/* Brand */}
      <div className="flex h-14 items-center justify-between border-b border-zinc-200/80 px-4">
        <Link href="/overview" className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-zinc-900 text-white">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <span className="text-[15px] font-semibold tracking-tight text-zinc-900">
            Nexa
          </span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Quick actions */}
      <div className="grid grid-cols-2 gap-2 px-3 pt-3 pb-2">
        <Button
          size="sm"
          variant="outline"
          className="justify-start gap-1.5 text-xs font-medium"
          onClick={() => setQuickTaskOpen(true)}
        >
          <Plus className="h-3.5 w-3.5 text-zinc-500" />
          New Task
        </Button>
        <Button
          size="sm"
          variant="outline"
          className="justify-start gap-1.5 text-xs font-medium"
          onClick={() => setQuickNoteOpen(true)}
        >
          <FileText className="h-3.5 w-3.5 text-zinc-500" />
          New Note
        </Button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2" aria-label="Primary">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center justify-between rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                active
                  ? "bg-zinc-100 text-zinc-950"
                  : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"
              )}
            >
              <span className="flex items-center gap-2.5">
                <Icon
                  className={cn(
                    "h-4 w-4",
                    active ? "text-zinc-900" : "text-zinc-400"
                  )}
                />
                {item.label}
              </span>
              {item.href === "/notifications" && unreadCount > 0 && (
                <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-zinc-900 px-1.5 text-[10px] font-semibold text-white">
                  {unreadCount > 99 ? "99+" : unreadCount}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      {/* User profile footer */}
      <div className="border-t border-zinc-200/80 p-3">
        <div className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-zinc-200 bg-zinc-100 text-xs font-semibold text-zinc-700">
              {getInitials(user.full_name)}
            </div>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-zinc-900">
                {user.full_name}
              </p>
              <p className="truncate text-[11px] text-zinc-500">{user.email}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => logout.mutate()}
            title="Sign out"
            className="rounded-md p-1.5 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700 cursor-pointer"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#fafafa]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-zinc-200/90 lg:block lg:sticky lg:top-0 lg:h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-zinc-950/30 backdrop-blur-[1px]"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 w-64 max-w-[80vw] border-r border-zinc-200 bg-white shadow-xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-zinc-200/80 bg-white/85 px-4 backdrop-blur-sm lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="rounded-md p-1.5 text-zinc-600 hover:bg-zinc-100 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-1.5 text-xs text-zinc-500">
              <CalendarDays className="h-3.5 w-3.5 text-zinc-400" />
              <span className="font-medium text-zinc-700">{todayFormatted}</span>
              <span className="hidden text-zinc-300 sm:inline">•</span>
              <span className="hidden text-zinc-400 sm:inline">{user.timezone}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setQuickNoteOpen(true)}
              className="hidden sm:inline-flex"
            >
              <StickyNote className="h-3.5 w-3.5 text-zinc-500" />
              Quick Note
            </Button>
            <Button size="sm" onClick={() => setQuickTaskOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              Quick Task
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 lg:px-8">
          {children}
        </main>
      </div>

      {/* Global Quick-Create Modals */}
      <TaskFormDialog
        open={quickTaskOpen}
        onOpenChange={setQuickTaskOpen}
        defaultReminderMinutes={user.default_reminder_minutes}
      />
      <NoteFormDialog open={quickNoteOpen} onOpenChange={setQuickNoteOpen} />
    </div>
  );
}
