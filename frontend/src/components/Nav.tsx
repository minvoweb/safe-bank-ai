"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

export const LINKS = [
  { href: "/tra-cuu", label: "Tra cứu" },
  { href: "/scam-checker", label: "Tin nhắn" },
  { href: "/fraud-detection", label: "Giao dịch" },
  { href: "/trust-check", label: "Cuộc gọi" },
  { href: "/image-check", label: "Ảnh & hóa đơn" },
  { href: "/safe-ai", label: "SAFE AI" },
  { href: "/bao-cao", label: "Báo cáo" },
  { href: "/game", label: "Game" },
  { href: "/risk-calculator", label: "Tính điểm" },
  { href: "/about", label: "Cách hoạt động" },
  { href: "/quan-tri", label: "Quản trị" },
];

export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-emerald-500 text-white shadow">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2">
          <path d="M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6l7-3z" />
          <path d="M9 12l2 2 4-4" />
        </svg>
      </span>
      <span className="text-lg font-extrabold tracking-tight text-navy">
        SAFE BANK <span className="text-brand-600">AI</span>
      </span>
    </span>
  );
}

export default function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
        <Link href="/" onClick={() => setOpen(false)}>
          <Logo />
        </Link>
        <nav className="hidden gap-0.5 lg:flex">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`whitespace-nowrap rounded-lg px-2.5 py-2 text-sm font-medium transition ${
                path === l.href ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
        <button className="rounded-lg p-2 lg:hidden" onClick={() => setOpen(!open)} aria-label="Mở menu">
          <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
      </div>
      {open && (
        <nav className="flex flex-col border-t border-slate-200 px-4 py-2 lg:hidden">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-lg px-3 py-2 text-slate-700">
              {l.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  );
}
