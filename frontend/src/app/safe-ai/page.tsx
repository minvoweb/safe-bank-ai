"use client";
import OtpNotice from "@/components/OtpNotice";
import { useEffect, useRef, useState } from "react";
import Markdown from "@/components/Markdown";
import { RiskBadge } from "@/components/RiskResult";
import { dropProps, usePastedImage } from "@/components/ImageDrop";
import { ocrImage, postJSON } from "@/lib/api";

type Code = "low" | "medium" | "high";
type Tool = { tool: string; value: string; level: string; level_code: Code; reasons?: string[] };
type Reply = {
  reply: string;
  risk: { level: string; level_code: Code; score: number; reasons: string[] } | null;
  tools: Tool[];
  engine: string;
  suggestions: string[];
  masked: boolean;
  emergency?: boolean;
  sources?: { title: string; heading: string; source: string }[];
};
type Msg = { role: "user" | "assistant"; content: string; data?: Reply };

const START = [
  "Có người gọi tự xưng nhân viên ngân hàng xin mã OTP, có đáng tin không?",
  "Kiểm tra số 0123456789 vừa gọi cho tôi",
  "Người lạ mời đầu tư lãi 30%/tháng, cam kết không rủi ro",
  "Tôi lỡ chuyển tiền cho kẻ lừa đảo, phải làm gì?",
  "Tôi vừa chuyển nhầm tiền",
  "Cách nhận biết website giả",
];

const RISK_BG: Record<Code, string> = { low: "border-emerald-200 bg-emerald-50", medium: "border-amber-200 bg-amber-50", high: "border-red-200 bg-red-50" };

export default function SafeAiPage() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, loading]);

  const fileRef = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState(false);
  async function sendImage(f: File) {
    if (!f.type.startsWith("image/") || loading || reading) return;
    setErr("");
    setReading(true);
    try {
      const r = await ocrImage(f);
      await send(`[Ảnh chụp màn hình] Kiểm tra giúp tôi nội dung này:\n${r.text}`);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setReading(false);
    }
  }
  usePastedImage(sendImage);

  async function send(text: string) {
    const t = text.trim();
    if (!t || loading) return;
    setErr("");
    setInput("");
    const history = msgs.slice(-10).map(({ role, content }) => ({ role, content }));
    setMsgs((m) => [...m, { role: "user", content: t }]);
    setLoading(true);
    try {
      const r = await postJSON<Reply>("/api/chat", { message: t, history });
      setMsgs((m) => [...m, { role: "assistant", content: r.reply, data: r }]);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  const last = [...msgs].reverse().find((m) => m.data)?.data;
  const chips = msgs.length ? last?.suggestions ?? [] : START;

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-4 flex items-center gap-3">
        <div className="grid h-12 w-12 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-emerald-500 text-2xl text-white shadow">🤖</div>
        <div>
          <h1 className="text-2xl font-extrabold text-navy">SAFE AI – Trợ lý an toàn giao dịch</h1>
          <p className="text-sm text-slate-600">Kể tình huống bạn gặp, SAFE AI đánh giá mức rủi ro và hướng dẫn bạn xử lý.</p>
        </div>
      </div>

      <div className="card flex h-[calc(100vh-260px)] min-h-[460px] flex-col overflow-hidden">
        <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50/60 p-4 sm:p-6">
          <div className="max-w-[85%] rounded-2xl rounded-tl-sm bg-white p-4 text-sm shadow-sm ring-1 ring-slate-200">
            Xin chào! Mình là <b>SAFE AI</b>. Bạn có thể dán tin nhắn lạ, kể về cuộc gọi đáng ngờ, hỏi về số điện thoại, số tài khoản,
            đường link hoặc lời mời đầu tư. Mình sẽ đánh giá theo 3 mức <b>Rủi ro thấp / Cần xác minh / Rủi ro cao</b>.
            <p className="mt-2 text-xs text-slate-500">🔒 Đừng gửi OTP, mật khẩu, mã PIN hay số thẻ cho bất kỳ ai, kể cả SAFE AI.</p>
          </div>

          {msgs.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="ml-auto max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-sm bg-brand-600 p-3 text-sm text-white">{m.content}</div>
            ) : (
              <div key={i} className="max-w-[92%] space-y-3 rounded-2xl rounded-tl-sm bg-white p-4 shadow-sm ring-1 ring-slate-200">
                {m.data?.masked && (
                  <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">🔒 Tin nhắn của bạn có mã/mật khẩu nên đã được che trước khi phân tích. Nếu đã lộ cho ai, hãy đổi mật khẩu và gọi ngân hàng ngay.</p>
                )}
                {m.data?.emergency && (
                  <p className="rounded-lg bg-red-600 px-3 py-2 text-xs font-semibold text-white">🚨 KHẨN CẤP: làm ngay các bước đầu tiên bên dưới, rồi gọi tổng đài ngân hàng và Công an 113.</p>
                )}
                {m.data?.risk && (
                  <div className={`flex flex-wrap items-center gap-2 rounded-xl border p-3 ${RISK_BG[m.data.risk.level_code]}`}>
                    <RiskBadge code={m.data.risk.level_code} label={m.data.risk.level} />
                    <span className="text-xs text-slate-600">Điểm rủi ro {Math.round(m.data.risk.score * 100)}/100</span>
                  </div>
                )}
                <Markdown text={m.content} />
                {!!m.data?.tools.length && (
                  <div className="space-y-1 border-t border-slate-100 pt-2">
                    <p className="text-xs font-semibold text-slate-500">Công cụ đã dùng</p>
                    {m.data.tools.map((t, j) => (
                      <div key={j} className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="text-slate-600">{t.tool}:</span>
                        <span className="font-mono text-slate-800">{t.value}</span>
                        <RiskBadge code={t.level_code} label={t.level} />
                      </div>
                    ))}
                  </div>
                )}
                {!!m.data?.sources?.length && (
                  <div className="border-t border-slate-100 pt-2 text-xs text-slate-500">
                    <p className="font-semibold">📚 Nguồn tham khảo trong Knowledge Base</p>
                    <ul className="mt-1 list-disc pl-5">
                      {m.data.sources.map((s, j) => <li key={j}>{s.heading || s.title} <span className="text-slate-400">({s.source})</span></li>)}
                    </ul>
                  </div>
                )}
                {m.data && <p className="text-[11px] text-slate-400">Trả lời bởi: {m.data.engine}</p>}
              </div>
            )
          )}
          {loading && <div className="w-fit rounded-2xl bg-white px-4 py-3 text-sm text-slate-500 shadow-sm ring-1 ring-slate-200">SAFE AI đang phân tích…</div>}
          {err && <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{err}</div>}
          <div ref={endRef} />
        </div>

        <div className="border-t border-slate-200 bg-white p-3">
          {!!chips.length && (
            <div className="mb-2 flex gap-2 overflow-x-auto pb-1">
              {chips.map((s) => (
                <button key={s} className="chip shrink-0 whitespace-nowrap" onClick={() => send(s)} disabled={loading}>{s}</button>
              ))}
            </div>
          )}
          <form {...dropProps(sendImage)} onSubmit={(e) => { e.preventDefault(); send(input); }} className="flex gap-2">
            <button type="button" title="Gửi ảnh chụp màn hình (hoặc dán Ctrl+V, kéo thả)" onClick={() => fileRef.current?.click()}
              className="rounded-xl border border-slate-300 px-3 text-lg hover:bg-slate-50" disabled={loading || reading}>{reading ? "⏳" : "🖼️"}</button>
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) sendImage(f); e.target.value = ""; }} />
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
              rows={1}
              placeholder="Nhập câu hỏi, dán tin nhắn đáng ngờ, hoặc dán ảnh chụp màn hình (Ctrl+V)…"
              className="max-h-32 flex-1 resize-none rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            />
            <button className="btn-primary px-5" disabled={loading || !input.trim()}>Gửi</button>
          </form>
          <div className="mt-2"><OtpNotice /></div>
          <p className="mt-2 text-xs text-slate-500">SAFE AI chỉ đưa ra cảnh báo dựa trên dấu hiệu, không khẳng định một người hay tài khoản là lừa đảo khi chưa có xác minh. Khẩn cấp: gọi tổng đài ngân hàng (số sau thẻ) hoặc Công an 113.</p>
        </div>
      </div>
    </div>
  );
}
