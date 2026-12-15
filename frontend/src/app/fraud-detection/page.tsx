"use client";
import { useState } from "react";
import PageHeader, { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import RiskResultView from "@/components/RiskResult";
import StatementUpload, { type TxFeatures } from "@/components/StatementUpload";
import { postJSON, type RiskResult } from "@/lib/api";

type Tx = {
  amount: number;
  avg_amount: number;
  hour: number;
  new_recipient: boolean;
  recipient_age_days: number;
  tx_last_24h: number;
  new_device: boolean;
  location_change: boolean;
  on_call: boolean;
  note: string;
};

const NORMAL: Tx = {
  amount: 350000, avg_amount: 1500000, hour: 12, new_recipient: false, recipient_age_days: 900,
  tx_last_24h: 1, new_device: false, location_change: false, on_call: false, note: "Tien an trua",
};
const SAMPLES: { label: string; tx: Tx }[] = [
  { label: "Giao dịch thường ngày", tx: NORMAL },
  {
    label: "Bị lừa chuyển 'tài khoản an toàn'",
    tx: { amount: 85000000, avg_amount: 2000000, hour: 23, new_recipient: true, recipient_age_days: 4, tx_last_24h: 3,
      new_device: false, location_change: false, on_call: true, note: "Chuyen tien vao tai khoan tam giu" },
  },
  {
    label: "Tài khoản bị chiếm quyền",
    tx: { amount: 30000000, avg_amount: 1200000, hour: 3, new_recipient: true, recipient_age_days: 10, tx_last_24h: 7,
      new_device: true, location_change: true, on_call: false, note: "" },
  },
  {
    label: "Chuyển khoản lớn hợp lệ",
    tx: { amount: 12000000, avg_amount: 3000000, hour: 10, new_recipient: false, recipient_age_days: 2000, tx_last_24h: 1,
      new_device: false, location_change: false, on_call: false, note: "Tra tien nha thang 12" },
  },
];

const FEATURE_VI: Record<string, string> = {
  amount_ratio: "Tỷ lệ số tiền / trung bình",
  log_amount: "Quy mô số tiền",
  hour: "Giờ giao dịch",
  is_night: "Giao dịch ban đêm",
  new_recipient: "Người nhận mới",
  recipient_age_days: "Tuổi tài khoản nhận",
  tx_last_24h: "Số GD trong 24h",
  new_device: "Thiết bị mới",
  location_change: "Đổi vị trí",
  urgent_note: "Nội dung khẩn cấp",
  on_call: "Đang trong cuộc gọi",
};

const fmt = (n: number) => new Intl.NumberFormat("vi-VN").format(n);

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl border p-3 text-sm transition ${checked ? "border-brand-500 bg-brand-50" : "border-slate-200"}`}>
      <span className="text-slate-700">{label}</span>
      <input type="checkbox" className="h-5 w-5 accent-brand-600" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
}

export default function FraudPage() {
  const [tx, setTx] = useState<Tx>(NORMAL);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<RiskResult | null>(null);
  const set = <K extends keyof Tx>(k: K, v: Tx[K]) => setTx((t) => ({ ...t, [k]: v }));
  const [mode, setMode] = useState<"upload" | "manual">("upload");

  function openDetail(f: TxFeatures, note: string) {
    setTx({ ...NORMAL, ...f, avg_amount: Math.round(f.avg_amount), new_device: false, location_change: false, on_call: false, note: note.slice(0, 300) });
    setResult(null);
    setMode("manual");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    setLoading(true);
    try {
      setResult(await postJSON<RiskResult>("/api/fraud-check", tx));
    } catch (e) {
      setErr((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  const fi = result?.feature_importance ?? {};
  const maxFi = Math.max(...Object.values(fi), 0.0001);

  return (
    <>
      <PageHeader
        tag="Chức năng 2"
        title="Fraud Detection – Giao dịch bất thường"
        desc="Tải bản sao kê hoặc ảnh chụp giao dịch: AI tự đọc từng giao dịch, so với thói quen chi tiêu của bạn và đánh dấu giao dịch đáng ngờ (Random Forest + Isolation Forest)."
      />
      <div className="mb-6 inline-grid grid-cols-2 gap-1 rounded-xl bg-slate-200/70 p-1 text-sm font-semibold">
        {([["upload", "📄 Tải sao kê / ảnh giao dịch"], ["manual", "✍️ Nhập tay một giao dịch"]] as const).map(([k, l]) => (
          <button type="button" key={k} onClick={() => setMode(k)}
            className={`rounded-lg px-4 py-2 transition ${mode === k ? "bg-white text-brand-700 shadow" : "text-slate-600 hover:text-slate-900"}`}>
            {l}
          </button>
        ))}
      </div>
      {mode === "upload" && <StatementUpload onDetail={openDetail} />}
      {mode === "manual" && (
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <div className="flex flex-wrap gap-2">
            {SAMPLES.map((s) => (
              <button type="button" key={s.label} className="chip" onClick={() => setTx(s.tx)}>
                {s.label}
              </button>
            ))}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-800">Số tiền chuyển (VND)</span>
              <input className="input" type="number" min={1} step="any" value={tx.amount} onChange={(e) => set("amount", Number(e.target.value))} />
              <span className="text-xs text-slate-500">{fmt(tx.amount)} đ</span>
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-800">Mức chuyển trung bình (VND)</span>
              <input className="input" type="number" min={1} step="any" value={tx.avg_amount} onChange={(e) => set("avg_amount", Number(e.target.value))} />
              <span className="text-xs text-slate-500">{fmt(tx.avg_amount)} đ</span>
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-800">Giờ giao dịch: {tx.hour}h</span>
              <input type="range" min={0} max={23} value={tx.hour} onChange={(e) => set("hour", Number(e.target.value))} className="w-full accent-brand-600" />
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-800">Số giao dịch trong 24h qua</span>
              <input className="input" type="number" min={0} max={500} value={tx.tx_last_24h} onChange={(e) => set("tx_last_24h", Number(e.target.value))} />
            </label>
            <label className="block sm:col-span-2">
              <span className="mb-1 block text-sm font-semibold text-slate-800">Tài khoản nhận đã mở được (ngày)</span>
              <input className="input" type="number" min={0} value={tx.recipient_age_days} onChange={(e) => set("recipient_age_days", Number(e.target.value))} />
            </label>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <Toggle label="Người nhận mới (chưa từng chuyển)" checked={tx.new_recipient} onChange={(v) => set("new_recipient", v)} />
            <Toggle label="Đăng nhập trên thiết bị mới" checked={tx.new_device} onChange={(v) => set("new_device", v)} />
            <Toggle label="Vị trí đăng nhập lạ" checked={tx.location_change} onChange={(v) => set("location_change", v)} />
            <Toggle label="Đang nghe điện thoại khi chuyển" checked={tx.on_call} onChange={(v) => set("on_call", v)} />
          </div>
          <label className="block">
            <span className="mb-1 block text-sm font-semibold text-slate-800">Nội dung chuyển khoản</span>
            <input className="input" value={tx.note} maxLength={300} onChange={(e) => set("note", e.target.value)} />
          </label>
          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading}>
            {loading && <Spinner />} {loading ? "Đang đánh giá..." : "Đánh giá giao dịch"}
          </button>
        </form>
        {result ? (
          <RiskResultView
            result={result}
            extra={
              Object.keys(fi).length > 0 && (
                <div>
                  <h3 className="mb-3 font-bold text-slate-900">Mức độ quan trọng của đặc trưng (mô hình)</h3>
                  <div className="space-y-2">
                    {Object.entries(fi).map(([k, v]) => (
                      <div key={k} className="grid grid-cols-[160px_1fr_40px] items-center gap-2 text-xs">
                        <span className="text-slate-600">{FEATURE_VI[k] ?? k}</span>
                        <div className="h-2 rounded bg-slate-100">
                          <div className="h-2 rounded bg-brand-500" style={{ width: `${(v / maxFi) * 100}%` }} />
                        </div>
                        <span className="text-right text-slate-500">{Math.round(v * 100)}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              )
            }
          />
        ) : (
          <EmptyResult text="Chọn một kịch bản hoặc nhập thông tin giao dịch rồi bấm Đánh giá." />
        )}
      </div>
      )}
    </>
  );
}
