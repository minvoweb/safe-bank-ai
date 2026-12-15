"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

export default function SafeAiFab() {
  const path = usePathname();
  if (path === "/safe-ai") return null;
  return (
    <Link
      href="/safe-ai"
      aria-label="Hỏi trợ lý SAFE AI"
      className="fixed bottom-4 right-4 z-40 flex items-center gap-2 rounded-full bg-brand-600 p-3 text-base font-bold text-white shadow-xl ring-4 ring-white transition hover:bg-brand-700 sm:px-4"
    >
      <span className="text-xl" aria-hidden>🤖</span> <span className="hidden sm:inline">Hỏi SAFE AI</span>
    </Link>
  );
}
