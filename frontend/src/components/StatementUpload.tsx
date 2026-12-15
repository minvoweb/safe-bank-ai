"use client";
import { useState } from "react";
import { dropProps, usePastedImage } from "./ImageDrop";
import { ErrorBox, Spinner } from "@/components/PageHeader";
import { RiskBadge } from "@/components/RiskResult";
import { postForm, type Signal } from "@/lib/api";

export type TxFeatures = {
  amount: number;
  avg_amount: number;
  hour: number;
  new_recipient: boolean;
  recipient_age_days: number;
  tx_last_24h: number;
};
type TxRow = {
  time: string;
  amount: number;
  direction: "in" | "out";
  counterparty: string;
  description: string;
  score?: number;
  level?: string;
  level_code?: "low" | "medium" | "high";
  signals?: Signal[];
  features?: TxFeatures;
};
type StatementResult = {
  source: string;
  bill_check?: { level: string; level_code: "low" | "medium" | "high"; score: number; signals: Signal[]; how_to_verify: string[] };
  summary: { total: number; outgoing: number; incoming: number; by_level: Record<string, number>; total_out: number; period: string };
  worst: { time: string; amount: number; score: number; level: string; level_code: "low" | "medium" | "high" };
  advice: string[];
  transactions: TxRow[];
  warnings: string[];
};

const fmt = (n: number) => new Intl.NumberFormat("vi-VN").format(Math.round(n));
const SAMPLES = [
  { label: "Sao kê mẫu (Excel)", file: "sao-ke-mau.xlsx" },
  { label: "Sao kê mẫu (PDF)", file: "sao-ke-mau.pdf" },
  { label: "Sao kê mẫu (CSV)", file: "sao-ke-mau.csv" },
  { label: "Ảnh chụp giao dịch mẫu", file: "anh-giao-dich-mau.png" },
];

export default function StatementUpload({ onDetail }: { onDetail: (f: TxFeatures, note: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [res, setRes] = useState<StatementResult | null>(null);
  const [open, setOpen] = useState<number | null>(0);
  const [onlyRisky, setOnlyRisky] = useState(false);
  const [extra, setExtra] = useState({ avg_amount: "", recipient_age_days: "", new_recipient: false, new_device: false, on_call: false, location_change: false });

  async function loadSample(name: string) {
    const blob = await (await fetch(`/mau/${name}`)).blob();
    setFile(new File([blob], name, { type: blob.type }));
    setRes(null);
  }

  function takeFile(f: File) {
    setFile(f); setRes(null);
    submit(undefined, f);
  }
  usePastedImage(takeFile);

  async function submit(e?: React.FormEvent, f0?: File) {
    e?.preventDefault();
    const file2 = f0 ?? file;
    if (!file2) return;
    setErr("");
    setLoading(true);
    const fd = new FormData();
    fd.append("file", file2, file2.name);
    if (extra.avg_amount) fd.append("avg_amount", extra.avg_amount);
    if (extra.recipient_age_days) fd.append("recipient_age_days", extra.recipient_age_days);
    (["new_recipient", "new_device", "on_call", "location_change"] as const).forEach((k) => extra[k] && fd.append(k, "true"));
    try {
      const r = await postForm<StatementResult>("/api/statement-check", fd);
      setRes(r);
      setOpen(0);
    } catch (e) {
      setErr((e as Error).message);
      setRes(null);
    } finally {
      setLoading(false);
    }
  }

  const rows = res ? res.transactions.filter((t) => !onlyRisky || (t.level_code && t.level_code !== "low")) : [];

  return (
    <div className="space-y-6">
      <form onSubmit={submit} className="card grid gap-6 p-6 lg:grid-cols-2">
        <div className="space-y-3">
          <label {...dropProps(takeFile)} className="flex min-h-[170px] cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center transition hover:border-brand-500 hover:bg-brand-50">
            <span className="text-4xl">📄</span>
            {file ? (
              <>
                <span className="font-semibold text-slate-800">{file.name}</span>
                <span className="text-xs text-slate-500">{(file.size / 1024).toFixed(0)} KB · bấm để chọn file khác</span>
              </>
            ) : (
              <>
                <span className="font-semibold text-slate-800">Tải bản sao kê hoặc ảnh chụp giao dịch</span>
                <span className="text-xs text-slate-500">Excel, CSV, PDF (xuất từ app/ internet banking) hoặc ảnh chụp màn hình PNG/JPG · kéo thả, hoặc sao chép ảnh rồi Ctrl+V để dán</span>
              </>
            )}
            <input type="file" className="hidden" accept=".csv,.xlsx,.xls,.pdf,image/png,image/jpeg,image/webp"
              onChange={(e) => { setFile(e.target.files?.[0] ?? null); setRes(null); }} />
          </label>
          <div className="flex flex-wrap gap-2">
            {SAMPLES.map((s) => (
              <button key={s.file} type="button" className="chip" onClick={() => loadSample(s.file)}>{s.label}</button>
            ))}
          </div>
        </div>
        <div className="space-y-3">
          <p className="text-sm font-semibold text-slate-800">
            Thông tin thêm cho giao dịch gần nhất <span className="font-normal text-slate-400">(tùy chọn – sao kê không có)</span>
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input className="input" type="number" min={0} placeholder="Mức chuyển trung bình (VND)" value={extra.avg_amount}
              onChange={(e) => setExtra({ ...extra, avg_amount: e.target.value })} />
            <input className="input" type="number" min={0} placeholder="Tài khoản nhận mở được (ngày)" value={extra.recipient_age_days}
              onChange={(e) => setExtra({ ...extra, recipient_age_days: e.target.value })} />
          </div>
          <div className="grid gap-2 text-sm sm:grid-cols-2">
            {([["new_recipient", "Người nhận lần đầu chuyển"], ["on_call", "Đang nghe điện thoại khi chuyển"], ["new_device", "Thiết bị mới đăng nhập"], ["location_change", "Vị trí đăng nhập lạ"]] as const).map(([k, l]) => (
              <label key={k} className={`flex cursor-pointer items-center justify-between rounded-xl border p-2.5 ${extra[k] ? "border-brand-500 bg-brand-50" : "border-slate-200"}`}>
                <span className="text-slate-700">{l}</span>
                <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={extra[k]} onChange={(e) => setExtra({ ...extra, [k]: e.target.checked })} />
              </label>
            ))}
          </div>
          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || !file}>
            {loading && <Spinner />} {loading ? "AI đang đọc và đánh giá..." : "Phân tích sao kê"}
          </button>
          <p className="text-xs text-slate-500">
            Ảnh chụp màn hình được đọc bằng AI (Groq vision) hoặc OCR trên máy. Hãy che số dư nếu không muốn chia sẻ.
          </p>
        </div>
      </form>

      {res && (
        <div className="card overflow-hidden" data-testid="statement-result">
          <div className="grid gap-4 border-b border-slate-100 p-6 sm:grid-cols-4">
            <div>
              <p className="text-xs text-slate-500">Nguồn · Kỳ sao kê</p>
              <p className="font-bold text-navy">{res.source}</p>
              <p className="text-xs text-slate-500">{res.summary.period}</p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Giao dịch</p>
              <p className="text-2xl font-extrabold text-navy">{res.summary.total}</p>
              <p className="text-xs text-slate-500">{res.summary.outgoing} chuyển đi · {res.summary.incoming} nhận vào</p>
            </div>
            <div>
              <p className="text-xs text-slate-500">Đánh giá giao dịch chuyển đi</p>
              <div className="mt-1 flex flex-wrap gap-1.5 text-xs font-semibold">
                <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Rủi ro cao {res.summary.by_level.high}</span>
                <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">Cần xác minh {res.summary.by_level.medium}</span>
                <span className="rounded bg-emerald-100 px-2 py-0.5 text-emerald-800">Rủi ro thấp {res.summary.by_level.low}</span>
              </div>
            </div>
            <div>
              <p className="text-xs text-slate-500">Rủi ro cao nhất</p>
              <RiskBadge code={res.worst.level_code} label={res.worst.level} />
              <p className="mt-1 text-xs text-slate-500">{fmt(res.worst.amount)} đ · {res.worst.time}</p>
            </div>
          </div>
          {res.bill_check && (
            <div className="border-b border-slate-100 px-6 py-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-navy">🧾 Kiểm tra ảnh có bị làm giả / chỉnh sửa:</span>
                <RiskBadge code={res.bill_check.level_code} label={res.bill_check.level} />
              </div>
              {res.bill_check.signals.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
                  {res.bill_check.signals.map((sg, i) => <li key={i}>{sg.message}</li>)}
                </ul>
              )}
              <p className="mt-2 text-xs text-slate-500">Chỉ mang tính cảnh báo. Cách chắc chắn: mở app ngân hàng kiểm tra số dư / lịch sử giao dịch. <a href="/image-check?mode=bill" className="font-semibold text-brand-600 underline">Kiểm tra chi tiết hóa đơn</a></p>
            </div>
          )}
          {res.warnings.map((w) => (
            <p key={w} className="border-b border-amber-100 bg-amber-50 px-6 py-2 text-xs text-amber-800">⚠ {w}</p>
          ))}
          <div className="flex items-center justify-between px-6 pt-4">
            <h3 className="font-bold text-navy">Danh sách giao dịch (mới nhất trước)</h3>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              <input type="checkbox" className="accent-brand-600" checked={onlyRisky} onChange={(e) => setOnlyRisky(e.target.checked)} />
              Chỉ hiện giao dịch đáng ngờ
            </label>
          </div>
          <div className="max-h-[560px] divide-y divide-slate-100 overflow-y-auto px-6 py-2">
            {rows.map((t, i) => (
              <div key={i} className="py-3">
                <button type="button" className="flex w-full items-center gap-3 text-left" onClick={() => setOpen(open === i ? null : i)}>
                  <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${t.direction === "in" ? "bg-slate-300" : t.level_code === "high" ? "bg-red-600" : t.level_code === "medium" ? "bg-amber-500" : "bg-emerald-500"}`} />
                  <span className="w-32 shrink-0 font-mono text-xs text-slate-500">{t.time}</span>
                  <span className="min-w-0 flex-1 truncate text-sm text-slate-800">{t.description || t.counterparty || "—"}</span>
                  <span className={`shrink-0 font-mono text-sm font-semibold ${t.direction === "in" ? "text-emerald-700" : "text-slate-900"}`}>
                    {t.direction === "in" ? "+" : "-"}{fmt(t.amount)}
                  </span>
                  <span className="w-28 shrink-0 text-right">
                    {t.level_code ? <RiskBadge code={t.level_code} label={t.level!} /> : <span className="text-xs text-slate-400">tiền vào</span>}
                  </span>
                </button>
                {open === i && t.direction === "out" && (
                  <div className="ml-6 mt-3 space-y-2 rounded-xl bg-slate-50 p-4 text-sm">
                    <p className="text-xs text-slate-500">Điểm rủi ro: <b className="text-slate-900">{Math.round((t.score ?? 0) * 100)}/100</b>{t.counterparty && <> · Người nhận: {t.counterparty}</>}</p>
                    {t.signals?.length ? (
                      <ul className="space-y-1">
                        {t.signals.map((s, j) => <li key={j} className="flex gap-2"><span className="text-red-500">●</span>{s.message}</li>)}
                      </ul>
                    ) : <p className="text-slate-600">Không có dấu hiệu bất thường.</p>}
                    {t.features && (
                      <button type="button" className="text-sm font-semibold text-brand-600 hover:underline"
                        onClick={() => onDetail(t.features!, t.description)}>
                        Đánh giá chi tiết giao dịch này (thêm thông tin thiết bị, cuộc gọi...) →
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="m-6 rounded-2xl bg-navy p-5 text-white">
            <h3 className="mb-2 font-bold">Đề xuất xử lý</h3>
            <ul className="space-y-1 text-sm text-slate-100">{res.advice.map((a) => <li key={a}>→ {a}</li>)}</ul>
          </div>
        </div>
      )}
    </div>
  );
}
