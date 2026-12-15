"use client";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";

const EXPECT = 50; // máy chủ Render miễn phí thường mất 30–60 giây để thức dậy

/**
 * Gọi /api/health ngay khi mở trang để "đánh thức" máy chủ trong lúc người dùng còn đang nhập liệu.
 * Nếu máy chủ trả lời chậm (đang ngủ) thì hiện thanh tiến trình ở góc màn hình.
 */
export default function ServerWarmup() {
  const [state, setState] = useState<"idle" | "waking" | "ready" | "error">("idle");
  const [sec, setSec] = useState(0);

  useEffect(() => {
    let done = false;
    const t0 = Date.now();
    const slow = setTimeout(() => { if (!done) setState("waking"); }, 1500);
    const tick = setInterval(() => setSec(Math.round((Date.now() - t0) / 1000)), 500);
    const ctrl = new AbortController();
    const kill = setTimeout(() => ctrl.abort(), 120_000);
    fetch(`${API_URL}/api/health`, { cache: "no-store", signal: ctrl.signal })
      .then((r) => {
        done = true;
        setState((s) => (s === "waking" ? "ready" : r.ok ? "idle" : "error"));
      })
      .catch(() => { done = true; setState("error"); })
      .finally(() => { clearTimeout(slow); clearInterval(tick); clearTimeout(kill); });
    return () => { clearTimeout(slow); clearInterval(tick); clearTimeout(kill); ctrl.abort(); };
  }, []);

  useEffect(() => {
    if (state === "ready") {
      const h = setTimeout(() => setState("idle"), 3000);
      return () => clearTimeout(h);
    }
  }, [state]);

  if (state === "idle") return null;
  const pct = Math.min(95, Math.round((sec / EXPECT) * 100));
  return (
    <div role="status" data-testid="server-warmup"
      className="fixed bottom-4 left-4 z-50 w-[min(92vw,360px)] rounded-2xl border border-slate-200 bg-white p-4 text-sm shadow-lg">
      {state === "waking" && (
        <>
          <p className="font-semibold text-navy">⏳ Đang đánh thức máy chủ AI… {sec}s</p>
          <p className="mt-1 text-xs text-slate-500">Máy chủ miễn phí tự ngủ khi lâu không dùng, lần đầu mở lại mất khoảng 30–60 giây. Bạn cứ nhập nội dung trong lúc chờ.</p>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-brand-500 transition-all duration-500" style={{ width: `${pct}%` }} />
          </div>
        </>
      )}
      {state === "ready" && <p className="font-semibold text-emerald-700">✓ Máy chủ đã sẵn sàng ({sec}s)</p>}
      {state === "error" && (
        <p className="text-red-700">Chưa kết nối được máy chủ AI. Kiểm tra mạng hoặc thử tải lại trang sau ít phút.
          <button className="ml-2 underline" onClick={() => setState("idle")}>Đóng</button></p>
      )}
    </div>
  );
}
