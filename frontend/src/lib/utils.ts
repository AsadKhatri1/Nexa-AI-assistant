import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "NX";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function formatDateTime(iso: string | null | undefined, tz?: string): string {
  if (!iso) return "No date";
  try {
    const date = new Date(iso);
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZone: tz || undefined,
    }).format(date);
  } catch {
    return iso;
  }
}

export function formatRelativeDate(iso: string | null | undefined): string {
  if (!iso) return "";
  try {
    const date = new Date(iso);
    const diffMs = date.getTime() - Date.now();
    const diffMin = Math.round(diffMs / 60000);
    const absMin = Math.abs(diffMin);

    if (absMin < 1) return "Just now";
    if (absMin < 60) {
      return diffMin > 0 ? `In ${absMin}m` : `${absMin}m ago`;
    }
    const diffHrs = Math.round(diffMin / 60);
    if (Math.abs(diffHrs) < 24) {
      return diffHrs > 0 ? `In ${diffHrs}h` : `${Math.abs(diffHrs)}h ago`;
    }
    const diffDays = Math.round(diffHrs / 24);
    if (Math.abs(diffDays) <= 7) {
      return diffDays > 0 ? `In ${diffDays}d` : `${Math.abs(diffDays)}d ago`;
    }
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
    }).format(date);
  } catch {
    return iso;
  }
}

export function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const outputArray = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}
