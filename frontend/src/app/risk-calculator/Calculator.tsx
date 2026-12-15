"use client";
import { useEffect, useMemo, useState } from "react";
import PageHeader, { ErrorBox } from "@/components/PageHeader";
import { getJSON, type RiskConfig } from "@/lib/api";

// Dự phòng khi chưa kết nối máy chủ: bộ trọng số Website theo đặc tả (bảng D)
const FALLBACK: RiskConfig = {
  levels: [
    { max: 25, label: "Rủi ro thấp", code: "low", meaning: "Chưa phát hiện dấu hiệu đáng kể." },
    { max: 50, label: "Rủi ro trung bình", code: "medium", meaning: "Có dấu hiệu cần xác minh thêm." },
    { max: 75, label: "Rủi ro cao", code: "high", meaning: "Có nhiều dấu hiệu đáng ngờ." },
    { max: 101, label: "Rủi ro rất cao", code: "high", meaning: "Có bằng chứng hoặc nhiều tín hiệu nghiêm trọng." },
  ],
  objects: {
    website: { title: "Website", origin: "Đặc tả SAFE TRANSFER (bảng D)", criteria: [
      { id: "phishing_feed", label: "Có cảnh báo phishing/malware đáng tin cậy", weight: 30 },
      { id: "brand_impersonation", label: "Giả mạo thương hiệu", weight: 25 },
      { id: "sensitive_collection", label: "Thu thập thông tin nhạy cảm bất thường", weight: 20 },
      { id: "suspicious_domain", label: "Tên miền có dấu hiệu giả mạo", weight: 15 },
      { id: "content_conflict", label: "Nội dung và thông tin liên hệ mâu thuẫn", weight: 10 },
    ] },
  },
};
const S_LABEL = ["Không phát hiện", "Dấu hiệu yếu", "Dấu hiệu trung bình", "Dấu hiệu mạnh", "Được xác minh rõ ràng"];
const COLOR: Record<string, string> = { low: "bg-emerald-500", medium: "bg-amber-500", high: "bg-red-600" };

export default function Calculator() {
  const [cfg, setCfg] = useState<RiskConfig>(FALLBACK);
  const [offline, setOffline] = useState(false);
  const [obj, setObj] = useState("website");
  const [vals, setVals] = useState<Record<string, number | null>>({});

  useEffect(() => {
    getJSON<RiskConfig>("/api/risk/config").then(setCfg).catch(() => setOffline(true));
  }, []);

  const spec = cfg.objects[obj] ?? cfg.objects.website;
  const calc = useMemo(() => {
    const rows = spec.criteria.map((c) => {
      const s = vals[c.id] === undefined ? 0 : vals[c.id];
      const pts = s === null ? null : (c.weight * s) / 4;
      return { ...c, s, pts };
    });
    const r = rows.reduce((a, x) => a + (x.pts ?? 0), 0);
    const rmax = rows.reduce((a, x) => a + (x.pts ?? x.weight), 0);
    const known = rows.reduce((a, x) => a + (x.pts === null ? 0 : x.weight), 0);
    const lv = cfg.levels.find((l) => r < l.max) ?? cfg.levels[cfg.levels.length - 1];
    return { rows, r, rmax, known, lv };
  }, [spec, vals, cfg.levels]);

  function setS(id: string, v: number | null) {
    setVals((x) => ({ ...x, [id]: v }));
  }

  return (
    <>
      <PageHeader tag="Minh bạch cách tính" title="SAFE Risk Calculator"
        desc="Thử thay đổi mức độ (0–4) của từng dấu hiệu để xem điểm rủi ro thay đổi thế nào. Đây đúng là công thức và bộ trọng số mà các công cụ kiểm tra đang dùng." />
      {offline && <div className="mb-4"><ErrorBox msg="Chưa kết nối được máy chủ – đang dùng bộ trọng số Website mặc định." /></div>}
      <div className="mb-6 flex flex-wrap gap-2">
        {Object.entries(cfg.objects).map(([k, o]) => (
          <button key={k} onClick={() => { setObj(k); setVals({}); }}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${obj === k ? "bg-brand-600 text-white shadow" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>
            {o.title}
          </button>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="card space-y-5 p-6" data-testid="calc-sliders">
          <p className="text-xs text-slate-500">Bộ trọng số: {spec.origin}</p>
          {calc.rows.map((c) => (
            <div key={c.id}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="font-semibold text-slate-800">{c.label}</p>
                <span className="shrink-0 rounded-md bg-slate-100 px-2 py-0.5 text-xs font-bold text-slate-700">{c.weight}%</span>
              </div>
              <div className="mt-2 flex items-center gap-3">
                <input type="range" min={0} max={4} step={1} value={c.s ?? 0} disabled={c.s === null}
                  onChange={(e) => setS(c.id, Number(e.target.value))} className="flex-1 accent-brand-600" aria-label={c.label} />
                <span className="w-8 text-center text-lg font-bold text-navy">{c.s === null ? "?" : c.s}</span>
              </div>
              <div className="mt-1 flex items-center justify-between text-xs">
                <span className="text-slate-500">{c.s === null ? "Chưa xác định – không tính bằng 0" : `${S_LABEL[c.s]} · ${c.pts!.toLocaleString("vi-VN")} điểm`}</span>
                <label className="flex items-center gap-1 text-slate-500">
                  <input type="checkbox" checked={c.s === null} onChange={(e) => setS(c.id, e.target.checked ? null : 0)} /> Không có dữ liệu
                </label>
              </div>
            </div>
          ))}
          <button className="chip" onClick={() => setVals({})}>Đặt lại</button>
        </div>
        <div className="space-y-4">
          <div className="card p-6 text-center" data-testid="calc-score">
            <p className="text-sm text-slate-500">Điểm rủi ro</p>
            <p className="text-5xl font-extrabold text-navy">{calc.r.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}<span className="text-xl text-slate-400">/100</span></p>
            <span className={`mt-3 inline-block rounded-full px-4 py-1 text-sm font-bold text-white ${COLOR[calc.lv.code]}`}>{calc.lv.label}</span>
            <p className="mt-2 text-sm text-slate-600">{calc.lv.meaning}</p>
            {calc.rmax > calc.r && <p className="mt-2 text-xs text-slate-500">Còn {100 - calc.known}% trọng số chưa xác định: điểm có thể lên tới {calc.rmax.toLocaleString("vi-VN")}.</p>}
            <div className="mt-4 h-3 overflow-hidden rounded-full bg-gradient-to-r from-emerald-200 via-amber-200 to-red-200">
              <div className={`h-full ${COLOR[calc.lv.code]}`} style={{ width: `${Math.max(calc.r, 2)}%` }} />
            </div>
            <div className="mt-1 grid grid-cols-4 text-[10px] text-slate-400"><span>0–24</span><span>25–49</span><span>50–74</span><span>75–100</span></div>
          </div>
          <div className="card p-5 text-sm text-slate-700">
            <p className="font-bold text-navy">Công thức</p>
            <p className="mt-1 font-mono">R = Σ Wᵢ × Sᵢ / 4</p>
            <p className="mt-2 text-xs">W: trọng số (%), S: mức độ 0–4. Độ tin cậy của dữ liệu hiển thị RIÊNG, không nhân vào điểm. Cảnh báo khẩn cấp (đòi OTP, mật khẩu, link phishing đã xác minh…) được bật ngay, không chờ điểm đạt 75.</p>
            <p className="mt-2 text-xs">Trọng số nằm trong file <code>backend/app/config/risk_weights.json</code>, có thể chỉnh và cần hiệu chỉnh bằng dữ liệu đã được chuyên gia kiểm duyệt.</p>
          </div>
          <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900">Công cụ thử nghiệm không kết nối dữ liệu thật. Điểm số không phải xác suất lừa đảo.</p>
        </div>
      </div>
    </>
  );
}
