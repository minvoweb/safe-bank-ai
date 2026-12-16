"use client";
import type { Intent, KnowledgeHit, RiskResult } from "@/lib/api";
import { ConfidenceBox, EmergencyBanner, EvidencePanel, LimitsBox, ReportHistory, ScoreTable, VerificationPanel } from "./RiskPanels";

const STYLE = {
  low: { bar: "bg-emerald-500", badge: "bg-emerald-100 text-emerald-800 border-emerald-300", title: "Chưa thấy dấu hiệu lừa đảo rõ ràng", icon: "✓" },
  medium: { bar: "bg-amber-500", badge: "bg-amber-100 text-amber-800 border-amber-300", title: "Hãy cẩn thận – cần kiểm tra thêm", icon: "!" },
  high: { bar: "bg-red-600", badge: "bg-red-100 text-red-800 border-red-300", title: "Nguy hiểm – nhiều dấu hiệu lừa đảo", icon: "⚠" },
} as const;

export function RiskBadge({ code, label }: { code: "low" | "medium" | "high"; label: string }) {
  return <span className={`rounded-full border px-3 py-1 text-sm font-bold ${STYLE[code].badge}`}>{label}</span>;
}

export function InfoTable({ data, title }: { data: Record<string, unknown>; title: string }) {
  const rows = Object.entries(data).filter(([k, v]) => !k.startsWith("_") && v !== null && v !== undefined && v !== "");
  if (!rows.length) return null;
  return (
    <div>
      <h3 className="mb-2 text-sm font-bold text-slate-900">{title}</h3>
      <dl className="divide-y divide-slate-100 rounded-xl border border-slate-200 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3 px-3 py-2">
            <dt className="text-slate-500">{k}</dt>
            <dd className="break-all text-right font-medium text-slate-800">{String(v)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function KnowledgePanel({ items }: { items: KnowledgeHit[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 className="mb-2 font-bold text-slate-900">📚 Kiến thức liên quan</h3>
      <div className="space-y-2">
        {items.map((k, i) => (
          <details key={i} className="rounded-xl border border-brand-100 bg-brand-50/50 p-3 text-sm">
            <summary className="cursor-pointer font-semibold text-brand-800">{k.title}</summary>
            <p className="mt-2 whitespace-pre-line text-slate-700">{k.text}</p>
            <p className="mt-1 text-xs text-slate-400">Nguồn: {k.source}</p>
          </details>
        ))}
      </div>
    </div>
  );
}

export function DbLayer({ db }: { db: NonNullable<RiskResult["db"]> }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className={`rounded-xl border p-3 text-sm ${db.verified ? "border-red-200 bg-red-50" : "border-slate-200 bg-slate-50"}`}>
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Lớp 1 · Cơ sở dữ liệu</p>
        <p className="mt-1 font-semibold text-slate-800">{db.verified ? "Có trong danh sách cảnh báo (dữ liệu mẫu)" : "Chưa có trong danh sách cảnh báo"}</p>
      </div>
      <div className={`rounded-xl border p-3 text-sm ${db.community ? "border-amber-200 bg-amber-50" : "border-slate-200 bg-slate-50"}`}>
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Lớp 3 · Cộng đồng báo cáo</p>
        <p className="mt-1 font-semibold text-slate-800">{db.community ? `${db.community} lượt phản ánh (chưa xác minh)` : "Chưa có phản ánh nào"}</p>
      </div>
    </div>
  );
}

const PLAIN = {
  low: "Chưa thấy dấu hiệu lừa đảo rõ ràng. Nếu việc này liên quan đến tiền, bạn vẫn nên tự kiểm tra lại qua kênh chính thức.",
  medium: "Hãy cẩn thận. Chưa chuyển tiền, chưa cung cấp thông tin cho tới khi bạn tự gọi lại số chính thức để kiểm tra.",
  high: "Không chuyển tiền, không đọc mã OTP, không bấm link. Hãy hỏi người thân hoặc gọi tổng đài ngân hàng (số in sau thẻ).",
} as const;

const QUIET = { bar: "bg-sky-500", badge: "bg-sky-50 text-sky-800 border-sky-200", title: "Chưa thấy dấu hiệu đáng ngờ", icon: "i" };
const QUIET_PLAIN = "Chưa thấy dấu hiệu đáng ngờ nào. Hệ thống chỉ chưa có đủ thông tin để kết luận chắc chắn, vì bạn chưa nhập nội dung người này nói hay nhắn.";
const QUIET_STEPS = [
  "Nếu người này đòi chuyển tiền, đọc mã OTP hay cài ứng dụng: hãy nhập nội dung họ nói vào ô bên trái để kiểm tra kỹ hơn.",
  "Không cung cấp OTP, mật khẩu cho bất kỳ ai, kể cả người xưng là ngân hàng hay công an.",
];

export default function RiskResultView({ result, extra, titles, plain }: {
  result: RiskResult; extra?: React.ReactNode; titles?: Record<"low" | "medium" | "high", string>;
  plain?: Partial<Record<"low" | "medium" | "high", string>>;
}) {
  const pct = result.risk ? Math.round(result.risk.score) : Math.round(result.score * 100);
  const urgent = !!result.risk?.emergency.length;
  // Thiếu dữ liệu nhưng điểm 0, không có dấu hiệu nào → không hiện cảnh báo màu cam, chỉ nhắc nhập thêm nội dung
  const quiet = result.level_code === "medium" && pct === 0 && !urgent && result.signals.length === 0;
  const s = quiet ? QUIET : STYLE[result.level_code];
  const steps = quiet ? QUIET_STEPS : result.advice.filter((a) => !a.startsWith("CẢNH BÁO KHẨN CẤP"));
  return (
    <div className="card overflow-hidden" data-testid="risk-result">
      <div className={`flex flex-wrap items-center justify-between gap-4 border-b p-6 ${urgent ? "border-red-200 bg-red-50" : "border-slate-100"}`}>
        <div className="flex items-center gap-4">
          <div className={`grid h-16 w-16 shrink-0 place-items-center rounded-2xl text-3xl font-bold text-white ${s.bar}`}>{s.icon}</div>
          <div>
            <p className="text-sm text-slate-500">Kết quả kiểm tra</p>
            <p className="text-2xl font-extrabold leading-tight text-slate-900">
              {urgent ? "DỪNG LẠI – có dấu hiệu lừa đảo nguy hiểm" : quiet ? s.title : titles?.[result.level_code] ?? s.title}
            </p>
          </div>
        </div>
        {quiet ? <span className={`rounded-full border px-3 py-1 text-sm font-bold ${s.badge}`}>{result.level}</span> : <RiskBadge code={result.level_code} label={result.level} />}
      </div>

      <div className="space-y-6 p-6">
        <div className={`rounded-2xl border-2 p-5 ${quiet ? "border-sky-200 bg-sky-50" : result.level_code === "high" ? "border-red-300 bg-red-50" : result.level_code === "medium" ? "border-amber-300 bg-amber-50" : "border-emerald-300 bg-emerald-50"}`} data-testid="plain-summary">
          <p className="text-lg font-semibold leading-relaxed text-slate-900">{quiet ? QUIET_PLAIN : plain?.[result.level_code] ?? PLAIN[result.level_code]}</p>
          {result.scenario_label && (
            <p className="mt-2 text-base text-slate-800" data-testid="scenario-label">
              <span className="font-semibold">Giống kiểu lừa đảo: </span>{result.scenario_label}
            </p>
          )}
          {!!steps.length && (
            <>
              <p className="mt-4 text-base font-bold text-slate-900">Việc nên làm ngay:</p>
              <ol className="mt-2 space-y-2 text-base leading-relaxed text-slate-800">
                {steps.slice(0, 4).map((a, i) => (
                  <li key={i} className="flex gap-3">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-white font-bold text-slate-700 ring-1 ring-slate-300">{i + 1}</span>
                    <span>{a}</span>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>

        {urgent && <EmergencyBanner items={result.risk!.emergency} />}

        <div>
          <div className="mb-2 flex justify-between text-base">
            <span className="font-medium text-slate-600">Điểm rủi ro</span>
            <span className="font-bold text-slate-900">{pct}/100</span>
          </div>
          <div className="relative h-4 overflow-hidden rounded-full bg-gradient-to-r from-emerald-200 via-amber-200 to-red-200">
            <div className={`h-full rounded-full ${s.bar} transition-all duration-700`} style={{ width: `${Math.max(pct, 3)}%` }} />
          </div>
          <div className="mt-1 grid grid-cols-4 text-xs text-slate-500">
            <span>0–24 Thấp</span>
            <span className="text-center">25–49 Trung bình</span>
            <span className="text-center">50–74 Cao</span>
            <span className="text-right">75–100 Rất cao</span>
          </div>
          {result.risk?.floor && result.risk.formula_score !== undefined && (
            <p className="mt-2 text-sm text-slate-600">
              Điểm theo công thức: {Math.round(result.risk.formula_score)}. Được nâng lên {Math.round(result.risk.floor.score)} vì {result.risk.floor.reasons[0]?.charAt(0).toLowerCase()}{result.risk.floor.reasons[0]?.slice(1)}.
            </p>
          )}
        </div>

        {result.db && <DbLayer db={result.db} />}
        {result.info && Object.keys(result.info).some((k) => !k.startsWith("_")) && <InfoTable data={result.info} title="Thông tin nhận dạng" />}

        {extra}

        <div>
          <h3 className="mb-3 text-lg font-bold text-slate-900">{result.signals.length ? `Vì sao có cảnh báo (${result.signals.length})` : "Dấu hiệu đáng ngờ"}</h3>
          {result.signals.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-4 text-base text-slate-600">Không phát hiện dấu hiệu đáng ngờ rõ ràng.</p>
          ) : (
            <ul className="space-y-2">
              {result.signals.map((sg, i) => (
                <li key={i} className="flex gap-3 rounded-xl border border-red-100 bg-red-50/60 p-3 text-base">
                  <span className="mt-0.5 text-red-600">●</span>
                  <span className="min-w-0">
                    <span className="text-slate-800">{sg.message}</span>
                    {sg.evidence && <span className="mt-1 block break-words text-sm text-slate-500">Trích: “{sg.evidence}”</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {!!result.safe_signals?.length && (
          <div>
            <h3 className="mb-3 text-lg font-bold text-slate-900">Dấu hiệu bình thường</h3>
            <ul className="space-y-2">
              {result.safe_signals.map((m, i) => (
                <li key={i} className="flex gap-3 rounded-xl border border-emerald-100 bg-emerald-50/60 p-3 text-base text-slate-800">
                  <span className="text-emerald-600">✓</span>
                  {m}
                </li>
              ))}
            </ul>
          </div>
        )}

        {!!result.report_history?.length && <ReportHistory items={result.report_history} />}

        <details className="group rounded-2xl border border-slate-200 bg-slate-50/60 p-4" data-testid="tech-details">
          <summary className="cursor-pointer select-none text-base font-semibold text-slate-700">
            Xem chi tiết cách chấm điểm (dành cho người muốn tìm hiểu thêm)
          </summary>
          <div className="mt-4 space-y-6">
            {result.verification && <VerificationPanel v={result.verification} />}
            {result.risk && <ScoreTable r={result.risk} />}
            {result.confidence && <ConfidenceBox c={result.confidence} />}
            {result.intent && (result.intent.elements.length > 0 || result.intent.assessment) && <IntentPanel it={result.intent} />}
            {result.ml_probability !== undefined && (
              <p className="text-xs text-slate-500">
                Mô hình học máy (chỉ là nguồn phụ, không quyết định điểm): <b>{Math.round(result.ml_probability * 100)}%</b>
                {result.anomaly !== undefined && <> · Giao dịch {result.anomaly ? "bất thường" : "bình thường"} so với thói quen</>}
              </p>
            )}
            <EvidencePanel result={result} />
            {!!result.limits?.length && <LimitsBox items={result.limits} />}
            {!!result.knowledge?.length && <KnowledgePanel items={result.knowledge} />}
          </div>
        </details>
      </div>
    </div>
  );
}


const GROUP_ORDER = ["Người yêu cầu tự nhận", "Lời hứa", "Yêu cầu", "Áp lực"];

export function IntentPanel({ it }: { it: Intent }) {
  const m = it.matches[0];
  return (
    <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-4 text-sm" data-testid="intent-panel">
      <h3 className="font-bold text-navy">🧠 Phân tích ý đồ (không chỉ dò từ khóa)</h3>
      {it.assessment && <p className="mt-2 font-semibold text-slate-800">{it.assessment}</p>}
      <p className="mt-2 text-slate-700">{it.reasoning}</p>
      {it.elements.length > 0 && (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {GROUP_ORDER.map((g) => {
            const xs = it.elements.filter((e) => e.group_vi === g);
            if (!xs.length) return null;
            return (
              <div key={g} className="rounded-lg bg-white p-2 ring-1 ring-slate-200">
                <p className="text-xs font-semibold text-slate-500">{g}</p>
                <ul className="mt-1 space-y-0.5">
                  {xs.map((e) => <li key={e.code} className="text-xs text-slate-700">• {e.label}</li>)}
                </ul>
              </div>
            );
          })}
        </div>
      )}
      {it.evidence.length > 0 && (
        <div className="mt-3">
          <p className="text-xs font-semibold text-slate-500">Trích đoạn làm bằng chứng</p>
          {it.evidence.map((q, i) => <blockquote key={i} className="mt-1 border-l-2 border-brand-400 pl-2 text-xs italic text-slate-600">“{q}”</blockquote>)}
        </div>
      )}
      {m && (
        <details className="mt-3 rounded-lg bg-white p-3 ring-1 ring-slate-200" open>
          <summary className="cursor-pointer font-semibold text-slate-800">Kịch bản {m.complete ? "khớp" : "gần giống"}: {m.title}</summary>
          <p className="mt-2 text-xs font-semibold text-slate-500">Kịch bản thường diễn ra</p>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-xs text-slate-600">{m.stages.map((x, i) => <li key={i}>{x}</li>)}</ol>
          {!!m.key_points.length && <p className="mt-2 text-xs"><b>Điểm mấu chốt:</b> {m.key_points.join(" ")}</p>}
          {!!m.handling.length && <p className="mt-1 text-xs"><b>Cách xử lý:</b> {m.handling.join(" ")}</p>}
          {!!m.sources.length && <p className="mt-1 text-[11px] text-slate-400">Nguồn: {m.sources.join("; ")}</p>}
        </details>
      )}
      <p className="mt-2 text-[11px] text-slate-400">Phân tích bởi: {it.engine}{it.confidence ? ` · độ chắc chắn ${it.confidence}` : ""}</p>
    </div>
  );
}
