"use client";
import { useEffect, useState } from "react";
import PageHeader from "@/components/PageHeader";
import { API_URL, getJSON } from "@/lib/api";

type M = { accuracy: number; precision: number; recall: number; f1: number; roc_auc: number; n_train: number; n_test: number; model: string };
type Metrics = { trained_at: string; note: string; sms: M; call: M; url: M; transaction: M };
type Stats = { total: number; storage: string; by_level: Record<string, number>; by_module: Record<string, number> };

const NAMES: Record<string, string> = {
  sms: "Tin nhắn (Scam Checker)",
  url: "Đường link (Scam Checker)",
  call: "Cuộc gọi (Trust Check)",
  transaction: "Giao dịch (Fraud Detection)",
};

const TECH = [
  ["Frontend", "Next.js, ReactJS, Tailwind CSS"],
  ["Backend", "Python, FastAPI"],
  ["Machine Learning", "Scikit-learn (Logistic Regression, Random Forest, Isolation Forest)"],
  ["Xử lý ngôn ngữ", "NLP: chuẩn hóa tiếng Việt, TF-IDF n-gram từ & ký tự"],
  ["Giọng nói", "Whisper (faster-whisper): chuyển ghi âm cuộc gọi thành văn bản tiếng Việt"],
  ["Xử lý dữ liệu", "Pandas, NumPy"],
  ["Cơ sở dữ liệu", "Supabase (lưu lịch sử kiểm tra – tùy chọn)"],
  ["Huấn luyện AI", "Google Colab / máy cá nhân (app/train.py)"],
  ["Deploy", "Vercel (frontend), Render (backend)"],
];

export default function AboutPage() {
  const [m, setM] = useState<Metrics | null>(null);
  const [s, setS] = useState<Stats | null>(null);
  const [err, setErr] = useState(false);

  useEffect(() => {
    getJSON<Metrics>("/api/metrics").then(setM).catch(() => setErr(true));
    getJSON<Stats>("/api/stats").then(setS).catch(() => {});
  }, []);

  return (
    <>
      <PageHeader
        tag="Kỹ thuật"
        title="Cách SAFE BANK AI hoạt động"
        desc="Mỗi chức năng kết hợp mô hình Machine Learning (học từ dữ liệu) với bộ luật nhận diện dấu hiệu (giải thích được), để vừa chính xác vừa cho người dùng biết VÌ SAO bị đánh giá rủi ro."
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card p-6 lg:col-span-2">
          <h2 className="text-lg font-bold text-navy">Kết quả kiểm thử mô hình</h2>
          {err && <p className="mt-3 text-sm text-red-600">Không tải được số liệu từ {API_URL}. Hãy bật backend.</p>}
          {m && (
            <>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-slate-500">
                      <th className="py-2 pr-3">Mô hình</th>
                      <th className="px-2">Accuracy</th>
                      <th className="px-2">Precision</th>
                      <th className="px-2">Recall</th>
                      <th className="px-2">F1</th>
                      <th className="px-2">ROC-AUC</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(["sms", "url", "call", "transaction"] as const).map((k) => (
                      <tr key={k} className="border-b last:border-0">
                        <td className="py-3 pr-3">
                          <b className="text-navy">{NAMES[k]}</b>
                          <span className="block text-xs text-slate-500">
                            {m[k].model} · train {m[k].n_train} / test {m[k].n_test}
                          </span>
                        </td>
                        {[m[k].accuracy, m[k].precision, m[k].recall, m[k].f1, m[k].roc_auc].map((v, i) => (
                          <td key={i} className="px-2 font-mono">{(v * 100).toFixed(1)}%</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-4 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
                Lưu ý: {m.note}. Số liệu cao do dữ liệu giả lập có cấu trúc rõ ràng; với dữ liệu thực tế, độ chính xác sẽ thấp hơn và cần thu thập thêm dữ liệu.
                Huấn luyện lúc {m.trained_at}.
              </p>
            </>
          )}
        </div>
        <div className="card p-6">
          <h2 className="text-lg font-bold text-navy">Thống kê sử dụng</h2>
          {s ? (
            <div className="mt-4 space-y-3 text-sm">
              <p>
                Tổng lượt kiểm tra: <b className="text-2xl text-brand-600">{s.total}</b>
              </p>
              <p className="flex gap-2">
                <span className="rounded bg-emerald-100 px-2 py-0.5 text-emerald-800">Thấp {s.by_level.low ?? 0}</span>
                <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">TB {s.by_level.medium ?? 0}</span>
                <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Cao {s.by_level.high ?? 0}</span>
              </p>
              <p className="text-xs text-slate-500">Lưu trữ: {s.storage === "supabase" ? "Supabase" : "bộ nhớ tạm (chưa cấu hình Supabase)"}</p>
            </div>
          ) : (
            <p className="mt-3 text-sm text-slate-500">Đang tải...</p>
          )}
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <h2 className="text-lg font-bold text-navy">Công nghệ sử dụng</h2>
          <dl className="mt-4 divide-y divide-slate-100 text-sm">
            {TECH.map(([k, v]) => (
              <div key={k} className="grid grid-cols-[140px_1fr] gap-3 py-2">
                <dt className="font-semibold text-slate-700">{k}</dt>
                <dd className="text-slate-600">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="card p-6">
          <h2 className="text-lg font-bold text-navy">Cách tính điểm rủi ro</h2>
          <ul className="mt-4 space-y-3 text-sm text-slate-600">
            <li><b className="text-navy">Tin nhắn / cuộc gọi:</b> 55% xác suất từ mô hình NLP + 45% điểm từ 13 nhóm dấu hiệu (OTP, đe dọa, giả danh, giữ bí mật, cài app lạ...). Link đáng ngờ trong tin nhắn làm tăng điểm.</li>
            <li><b className="text-navy">Đường link:</b> Random Forest trên 12 đặc trưng (đuôi tên miền, IP, link rút gọn, tên miền nhái, HTTPS...).</li>
            <li><b className="text-navy">Giao dịch:</b> 85% xác suất từ Random Forest + 15% nếu Isolation Forest phát hiện bất thường.</li>
            <li><b className="text-navy">Phân mức:</b> dưới 35 điểm = Thấp, 35–64 = Trung bình, từ 65 = Cao.</li>
          </ul>
        </div>
      </div>
    </>
  );
}
