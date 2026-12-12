import { Sparkles } from "lucide-react";

export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col justify-center bg-[#fafafa] px-4 py-12">
      <div className="mx-auto w-full max-w-[400px]">
        <div className="mb-8 flex flex-col items-center text-center">
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-zinc-900 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <span className="text-lg font-semibold tracking-tight text-zinc-900">
            Nexa
          </span>
          <p className="mt-1 text-xs text-zinc-500">
            Your AI-powered personal productivity assistant
          </p>
        </div>
        <div className="rounded-xl border border-zinc-200/90 bg-white p-7 shadow-[0_2px_8px_rgba(16,24,40,0.04)]">
          {children}
        </div>
      </div>
    </div>
  );
}
