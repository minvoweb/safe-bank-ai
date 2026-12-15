"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

export default function SafeAiFab() {
  const path = usePathname();
  if (path === "/safe-ai") return null;
  return (
    <Link
      href="/safe-ai"
      className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full bg-brand-600 px-4 py-3 text-sm font-bold text-white shadow-xl transition hover:bg-brand-700"
    >
      <span className="text-lg">🤖</span> Hỏi SAFE AI
    </Link>
  );
}
