"use client";
import type { Intent, KnowledgeHit, RiskResult } from "@/lib/api";
import { ConfidenceBox, EmergencyBanner, EvidencePanel, LimitsBox, ReportHistory, ScoreTable, VerificationPanel } from "./RiskPanels";

const STYLE = {
  low: { bar: "bg-emerald-500", badge: "bg-emerald-100 text-emerald-800 border-emerald-300", title: "Chưa thấy dấu hiệu rủi ro rõ ràng", icon: "✓" },
  medium: { bar: "bg-amber-500", badge: "bg-amber-100 text-amber-800 border-amber-300", title: "Cần xác minh thêm trước khi tin", icon: "!" },
  high: { bar: "bg-red-600", badge: "bg-red-100 text-red-800 border-red-300", title: "Rủi ro cao – nhiều dấu hiệu lừa đảo", icon: "⚠" },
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
      <h3 className="mb-2 font-bold text-slate-900">📚 Kiến thức liên quan (Knowledge Base)</h3>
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

export default function RiskResultView({ result, extra, titles }: { result: RiskResult; extra?: React.ReactNode; titles?: Record<"low" | "medium" | "high", string> }) {
  const s = STYLE[result.level_code];
  const pct = result.risk ? Math.round(result.risk.score) : Math.round(result.score * 100);
  return (
    <div className="card overflow-hidden" data-testid="risk-result">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 p-6">
        <div className="flex items-center gap-4">
          <div className={`grid h-14 w-14 place-items-center rounded-2xl text-2xl font-bold text-white ${s.bar}`}>{s.icon}</div>
          <div>
            <p className="text-sm text-slate-500">Kết quả đánh giá</p>
            <p className="text-xl font-bold text-slate-900">{titles?.[result.level_code] ?? s.title}</p>
          </div>
        </div>
        <RiskBadge code={result.level_code} label={result.level} />
      </div>

      <div className="space-y-6 p-6">
        <div>
          <div className="mb-2 flex justify-between text-sm">
            <span className="font-medium text-slate-600">Điểm rủi ro</span>
            <span className="font-bold text-slate-900">{pct}/100</span>
          </div>
          <div className="relative h-3 overflow-hidden rounded-full bg-gradient-to-r from-emerald-200 via-amber-200 to-red-200">
            <div className={`h-full rounded-full ${s.bar} transition-all duration-700`} style={{ width: `${Math.max(pct, 3)}%` }} />
          </div>
          <div className="mt-1 grid grid-cols-4 text-[11px] text-slate-400">
            <span>0–24 Thấp</span>
            <span className="text-center">25–49 Trung bình</span>
            <span className="text-center">50–74 Cao</span>
            <span className="text-right">75–100 Rất cao</span>
          </div>
          {result.risk && result.risk.score_max > result.risk.score && (
            <p className="mt-1 text-xs text-slate-500">Khoảng điểm có thể: {Math.round(result.risk.score)}–{Math.round(result.risk.score_max)} (còn {100 - result.risk.coverage}% trọng số chưa xác định)</p>
          )}
          {result.ml_probability !== undefined && (
            <p className="mt-3 text-xs text-slate-500">
              AI Detection · Xác suất mô hình học máy (chỉ là một nguồn phụ, không quyết định điểm): <b>{Math.round(result.ml_probability * 100)}%</b>
              {result.rule_score !== undefined && (
                <>
                  {" "}· Điểm từ bộ luật nhận diện dấu hiệu: <b>{Math.round(result.rule_score * 100)}%</b>
                </>
              )}
              {result.anomaly !== undefined && (
                <>
                  {" "}· Isolation Forest: <b>{result.anomaly ? "bất thường" : "bình thường"}</b>
                </>
              )}
            </p>
          )}
        </div>

        {!!result.risk?.emergency.length && <EmergencyBanner items={result.risk.emergency} />}
        {result.verification && <VerificationPanel v={result.verification} />}
        {result.risk && <ScoreTable r={result.risk} />}
        {result.confidence && <ConfidenceBox c={result.confidence} />}
        {result.db && <DbLayer db={result.db} />}
        {result.info && Object.keys(result.info).some((k) => !k.startsWith("_")) && <InfoTable data={result.info} title="Thông tin nhận dạng" />}

        {result.intent && (result.intent.elements.length > 0 || result.intent.assessment) && <IntentPanel it={result.intent} />}

        {(!!result.scenarios?.length || !!result.labels?.length) && (
          <div className="rounded-xl border border-slate-200 p-3 text-sm">
            {!!result.scenarios?.length && (
              <p><span className="font-semibold text-slate-700">Khớp kịch bản: </span>{result.scenarios.join(" · ")}</p>
            )}
            {!!result.labels?.length && (
              <div className="mt-1 flex flex-wrap gap-1.5">
                {result.labels.map((l) => <span key={l} className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-700">{l}</span>)}
              </div>
            )}
          </div>
        )}

        {extra}

        <div>
          <h3 className="mb-3 font-bold text-slate-900">Dấu hiệu đáng ngờ phát hiện được ({result.signals.length})</h3>
          {result.signals.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">Không phát hiện dấu hiệu đáng ngờ rõ ràng.</p>
          ) : (
            <ul className="space-y-2">
              {result.signals.map((sg, i) => (
                <li key={i} className="flex gap-3 rounded-xl border border-red-100 bg-red-50/60 p-3 text-sm">
                  <span className="mt-0.5 text-red-600">●</span>
                  <span>
                    <span className="text-slate-800">{sg.message}</span>
                    {sg.evidence && <span className="mt-1 block break-all text-xs text-slate-500">Bằng chứng: “{sg.evidence}”</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {!!result.safe_signals?.length && (
          <div>
            <h3 className="mb-3 font-bold text-slate-900">Dấu hiệu an toàn</h3>
            <ul className="space-y-2">
              {result.safe_signals.map((m, i) => (
                <li key={i} className="flex gap-3 rounded-xl border border-emerald-100 bg-emerald-50/60 p-3 text-sm text-slate-800">
                  <span className="text-emerald-600">✓</span>
                  {m}
                </li>
              ))}
            </ul>
          </div>
        )}

        {!!result.keywords?.length && (
          <div>
            <h3 className="mb-2 font-bold text-slate-900">Từ khóa AI chú ý (NLP)</h3>
            <div className="flex flex-wrap gap-2">
              {result.keywords.map((k) => (
                <span key={k} className="rounded-lg bg-slate-100 px-2.5 py-1 font-mono text-xs text-slate-700">
                  {k}
                </span>
              ))}
            </div>
          </div>
        )}

        {!!result.report_history?.length && <ReportHistory items={result.report_history} />}
        <EvidencePanel result={result} />
        {!!result.limits?.length && <LimitsBox items={result.limits} />}
        {!!result.knowledge?.length && <KnowledgePanel items={result.knowledge} />}

        <div className="rounded-2xl bg-navy p-5 text-white">
          <h3 className="mb-3 font-bold">Đề xuất xử lý</h3>
          <ul className="space-y-2 text-sm text-slate-100">
            {result.advice.map((a, i) => (
              <li key={i} className="flex gap-2">
                <span className="text-emerald-300">→</span>
                {a}
              </li>
            ))}
          </ul>
        </div>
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
          <summary className="cursor-pointer font-semibold text-slate-800">Kịch bản {m.complete ? "khớp" : "gần giống"}: {m.id} – {m.title}</summary>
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
