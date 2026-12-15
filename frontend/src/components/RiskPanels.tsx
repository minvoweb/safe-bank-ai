"use client";
import type { Confidence, RiskBlock, RiskResult, VStatus, Verification } from "@/lib/api";

const VSTYLE: Record<VStatus, string> = {
  verified: "border-emerald-300 bg-emerald-50 text-emerald-800",
  unverified: "border-amber-300 bg-amber-50 text-amber-800",
  suspicious: "border-red-300 bg-red-50 text-red-800",
  unknown: "border-slate-300 bg-slate-100 text-slate-700",
};
const VICON: Record<VStatus, string> = { verified: "✓", unverified: "?", suspicious: "⚠", unknown: "–" };

export function EmergencyBanner({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="rounded-2xl border-2 border-red-500 bg-red-600 p-4 text-white shadow" data-testid="emergency">
      <p className="text-lg font-extrabold">🚨 CẢNH BÁO KHẨN CẤP</p>
      <ul className="mt-1 list-disc pl-5 text-sm">{items.map((x) => <li key={x}>{x}</li>)}</ul>
      <p className="mt-2 text-sm font-semibold">Dừng lại ngay: không cung cấp OTP, mật khẩu, không bấm link, không chuyển tiền. Cảnh báo này không chờ tổng điểm.</p>
    </div>
  );
}

export function VerificationPanel({ v }: { v: Verification }) {
  const dims: [string, string, keyof Verification][] = [
    ["Hợp lệ", "Đúng định dạng, có tồn tại", "valid"],
    ["Chính chủ", "Thuộc đúng người / tổ chức", "ownership"],
    ["An toàn", "Có liên quan lừa đảo không", "safety"],
  ];
  return (
    <div data-testid="verification">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-bold text-slate-900">Kết quả xác minh (3 chiều)</h3>
        <span className={`rounded-full border px-3 py-1 text-sm font-bold ${VSTYLE[v.overall.status]}`}>{VICON[v.overall.status]} {v.overall.label}</span>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        {dims.map(([t, sub, k]) => {
          const d = v[k] as Verification["valid"];
          return (
            <div key={k} className={`rounded-xl border p-3 text-sm ${VSTYLE[d.status]}`}>
              <p className="text-xs font-semibold uppercase tracking-wide opacity-70">{t} · {sub}</p>
              <p className="mt-1 font-bold">{VICON[d.status]} {d.label}</p>
              <p className="mt-1 text-xs leading-snug text-slate-700">{d.note}</p>
            </div>
          );
        })}
      </div>
      <p className="mt-2 text-sm font-medium text-slate-700">{v.summary}</p>
    </div>
  );
}

export function ScoreTable({ r }: { r: RiskBlock }) {
  return (
    <div data-testid="score-table">
      <h3 className="font-bold text-slate-900">Bảng tính điểm – {r.object_title}</h3>
      <p className="mb-2 text-xs text-slate-500">{r.formula} · Trọng số: {r.weights_origin}</p>
      <div className="overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs text-slate-500">
            <tr><th className="p-2">Dấu hiệu</th><th className="p-2 text-right">Trọng số</th><th className="p-2 text-center">Mức S (0–4)</th><th className="p-2 text-right">Điểm</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {r.rows.map((x) => (
              <tr key={x.id} className={x.s === null ? "bg-slate-50/70" : x.s >= 3 ? "bg-red-50/60" : x.s >= 1 ? "bg-amber-50/50" : ""}>
                <td className="p-2 align-top">
                  <p className="font-medium text-slate-800">{x.label}</p>
                  {[...x.evidence, ...(x.s === null || x.s === 0 ? x.notes : [])].slice(0, 2).map((e, i) => (
                    <p key={i} className="mt-0.5 text-xs text-slate-500">{e}</p>
                  ))}
                  {!!x.sources.length && <p className="mt-0.5 text-[11px] text-slate-400">Nguồn: {x.sources.join("; ")}</p>}
                </td>
                <td className="p-2 text-right align-top">{x.weight}%</td>
                <td className="p-2 text-center align-top">{x.s === null ? <span className="text-xs italic text-slate-500">Chưa xác định</span> : <span title={x.s_label}><b>{x.s}</b> <span className="text-xs text-slate-500">{x.s_label}</span></span>}</td>
                <td className="p-2 text-right align-top font-semibold">{x.points === null ? "–" : x.points.toLocaleString("vi-VN")}</td>
              </tr>
            ))}
          </tbody>
          <tfoot className="bg-slate-50 font-bold">
            <tr><td className="p-2">Tổng theo công thức</td><td className="p-2 text-right">100%</td><td /><td className="p-2 text-right">{(r.formula_score ?? r.score).toLocaleString("vi-VN")}</td></tr>
            {r.floor && (
              <tr className="bg-red-50 text-red-800">
                <td className="p-2" colSpan={3}>
                  Áp sàn cảnh báo: {r.floor.reasons.join("; ")}
                  <span className="block text-[11px] font-normal text-red-700/80">{r.floor.note}</span>
                </td>
                <td className="p-2 text-right">{r.floor.score.toLocaleString("vi-VN")}</td>
              </tr>
            )}
          </tfoot>
        </table>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Có dữ liệu cho {r.coverage}% trọng số.{" "}
        {r.score_max > r.score && <>Các tiêu chí “chưa xác định” không tính bằng 0: nếu đều xấu nhất, điểm có thể lên tới <b>{Math.round(r.score_max)}</b>. </>}
        Điểm số không phải xác suất lừa đảo.
      </p>
    </div>
  );
}

export function ConfidenceBox({ c }: { c: Confidence }) {
  const color = c.score >= 4 ? "text-emerald-700" : c.score === 3 ? "text-brand-700" : c.score === 2 ? "text-amber-700" : "text-slate-600";
  return (
    <div className="rounded-xl border border-slate-200 p-3 text-sm" data-testid="confidence">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Độ tin cậy của dữ liệu</p>
      <p className={`mt-1 text-lg font-bold ${color}`}>{c.level}</p>
      <p className="text-xs text-slate-600">{c.reason}</p>
      <p className="mt-1 text-[11px] text-slate-400">{c.note}</p>
    </div>
  );
}

function fmt(t?: string) {
  if (!t) return "—";
  const d = new Date(t.replace(" ", "T"));
  return isNaN(d.getTime()) ? t : d.toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

export function EvidencePanel({ result }: { result: RiskResult }) {
  const ev = result.evidence;
  if (!ev) return null;
  const items = ev.items.filter((x, i, a) => a.findIndex((y) => y.source === x.source && y.finding === x.finding) === i);
  return (
    <details className="rounded-xl border border-slate-200 p-3 text-sm" data-testid="evidence">
      <summary className="cursor-pointer font-bold text-slate-900">Nguồn đối chiếu & thời điểm cập nhật ({items.length})</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="text-left text-slate-500"><tr><th className="p-1.5">Nguồn</th><th className="p-1.5">Kết quả</th><th className="p-1.5">Loại nguồn</th><th className="p-1.5">Cập nhật</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((x, i) => (
              <tr key={i}><td className="p-1.5 font-medium text-slate-700">{x.source}</td><td className="p-1.5 text-slate-600">{x.finding}</td>
                <td className="p-1.5 text-slate-500">{x.tier_label}</td><td className="whitespace-nowrap p-1.5 text-slate-500">{fmt(x.updated_at)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] text-slate-400">Thời điểm kiểm tra: {fmt(ev.checked_at)} · Mã bằng chứng: {ev.id}</p>
    </details>
  );
}

export function ReportHistory({ items }: { items: NonNullable<RiskResult["report_history"]> }) {
  if (!items.length) return null;
  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-sm">
      <h3 className="font-bold text-slate-900">Lịch sử phản ánh ({items.length})</h3>
      <ul className="mt-1 space-y-1">
        {items.map((x, i) => (
          <li key={i} className="text-xs text-slate-700"><b>{fmt(x.time)}</b> · {x.category}{x.content ? ` – ${x.content}` : ""} <span className="text-slate-400">({x.evidence})</span></li>
        ))}
      </ul>
    </div>
  );
}

export function LimitsBox({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm">
      <h3 className="font-bold text-slate-900">Giới hạn của kết quả</h3>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-slate-600">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
    </div>
  );
}
