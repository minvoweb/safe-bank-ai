"use client";
import { useCallback, useEffect, useState } from "react";
import PageHeader, { ErrorBox, Spinner } from "@/components/PageHeader";
import { getJSON, postJSON } from "@/lib/api";

const TYPES = [
  ["phone", "Số điện thoại"],
  ["bank_account", "Số tài khoản"],
  ["domain", "Tên miền / website"],
  ["social", "Tài khoản mạng xã hội"],
  ["email", "Email"],
  ["other", "Khác"],
];
const CATEGORIES = ["Giả danh ngân hàng", "Giả danh công an / cơ quan nhà nước", "Lừa đầu tư, tiền ảo", "Việc nhẹ lương cao", "Bán hàng online, bill giả", "Trúng thưởng, quà tặng", "Vay tiền online", "Khác"];

type Stats = {
  verified_total: number;
  community_total: number;
  storage: string;
  recent: { type: string; type_label: string; value: string; category: string; created_at: string }[];
};

export default function ReportPage() {
  const [form, setForm] = useState({ type: "phone", value: "", category: CATEGORIES[0], description: "" });
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState<{ count: number } | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);

  const load = useCallback(() => getJSON<Stats>("/api/reports/stats").then(setStats).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    setLoading(true);
    try {
      const r = await postJSON<{ total_reports: number }>("/api/reports", form);
      setDone({ count: r.total_reports });
      setForm({ ...form, value: "", description: "" });
      load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  const input = "w-full rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

  return (
    <>
      <PageHeader
        tag="Cộng đồng"
        title="Báo cáo lừa đảo"
        desc="Bạn gặp số điện thoại, tài khoản, đường link hay trang mạng xã hội lừa đảo? Gửi báo cáo để cảnh báo người khác. Báo cáo là lớp bảo vệ thứ 3 trong mô hình của SAFE BANK AI."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm font-semibold text-slate-700">Loại thông tin
              <select className={`${input} mt-1 bg-white`} value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
                {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
            <label className="block text-sm font-semibold text-slate-700">Hình thức lừa đảo
              <select className={`${input} mt-1 bg-white`} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
          </div>
          <label className="block text-sm font-semibold text-slate-700">Số điện thoại / số tài khoản / link
            <input className={`${input} mt-1`} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required minLength={3} />
          </label>
          <label className="block text-sm font-semibold text-slate-700">Mô tả ngắn (tùy chọn)
            <textarea className={`${input} mt-1 h-24`} value={form.description} maxLength={500} onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="VD: Gọi tự xưng nhân viên ngân hàng, yêu cầu đọc mã OTP để hoàn tiền" />
          </label>
          <p className="rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
            🔒 Không ghi OTP, mật khẩu, số thẻ hay thông tin cá nhân của bạn vào báo cáo. Báo cáo cộng đồng chưa được xác minh nên chỉ
            làm hệ thống cảnh báo <b>“Cần xác minh”</b>; từ 3 báo cáo trở lên mới lên <b>“Rủi ro cao”</b>. Vui lòng chỉ báo cáo đúng sự thật.
          </p>
          {err && <ErrorBox msg={err} />}
          {done && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">Cảm ơn bạn! Đã ghi nhận báo cáo (hiện có {done.count} phản ánh cho thông tin này).</div>}
          <button className="btn-primary w-full" disabled={loading}>{loading && <Spinner />} Gửi báo cáo</button>
          <p className="text-xs text-slate-500">Nếu đã bị mất tiền: gọi ngay tổng đài ngân hàng (số in sau thẻ) để yêu cầu phong tỏa, và trình báo công an nơi gần nhất.</p>
        </form>

        <div className="card p-6">
          <h2 className="text-lg font-bold text-navy">Dữ liệu cảnh báo</h2>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-red-50 p-4"><p className="text-3xl font-extrabold text-red-700">{stats?.verified_total ?? "–"}</p><p className="text-xs text-slate-600">mục trong danh sách cảnh báo (dữ liệu mẫu)</p></div>
            <div className="rounded-xl bg-amber-50 p-4"><p className="text-3xl font-extrabold text-amber-700">{stats?.community_total ?? "–"}</p><p className="text-xs text-slate-600">báo cáo từ cộng đồng</p></div>
          </div>
          <h3 className="mb-2 mt-6 text-sm font-bold text-slate-900">Báo cáo gần đây</h3>
          {stats?.recent.length ? (
            <ul className="divide-y divide-slate-100 text-sm">
              {stats.recent.map((r, i) => (
                <li key={i} className="flex items-center justify-between gap-3 py-2">
                  <span><span className="font-mono text-slate-800">{r.value}</span><span className="block text-xs text-slate-500">{r.type_label} · {r.category}</span></span>
                  <span className="shrink-0 text-xs text-slate-400">{(r.created_at || "").slice(0, 10)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">Chưa có báo cáo nào.</p>
          )}
          <p className="mt-4 text-xs text-slate-500">Thông tin được che bớt để bảo vệ quyền riêng tư. {stats?.storage === "supabase" ? "" : "Bản demo lưu tạm trên máy chủ, có thể bị xóa khi máy chủ khởi động lại."}</p>
        </div>
      </div>
    </>
  );
}
