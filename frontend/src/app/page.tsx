"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { getAccessToken } from "@/lib/auth";

export default function RootPage() {
  const router = useRouter();

  useEffect(() => {
    const token = getAccessToken();
    router.replace(token ? "/overview" : "/login");
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#fafafa]">
      <div className="flex items-center gap-2.5 text-sm text-zinc-500">
        <div className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-300 border-t-zinc-900" />
        <span>Loading Nexa...</span>
      </div>
    </div>
  );
}
