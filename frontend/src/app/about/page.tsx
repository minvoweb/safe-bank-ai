"use client";
import { useEffect, useState } from "react";
import PageHeader from "@/components/PageHeader";
import { API_URL, getJSON } from "@/lib/api";

type M = { accuracy: number; precision: number; recall: number; f1: number; roc_auc: number; n_train: number; n_test: number; model: string };
type Data = { total: number; scam: number; legit: number; by_source?: Record<string, number> };
type PRF = { accuracy: number; precision: number; recall: number };
type Realistic = { n: number; excluded_overlap: number; scam: number; legit: number; ml_only: PRF; system: PRF; note: string };
type Metrics = { trained_at: string; note: string; sms: M & { data?: Data }; call: M & { data?: Data }; url: M; transaction: M; realistic?: Realistic };
const SRC: Record<string, string> = { clean: "câu chuẩn", stt: "kiểu giọng nói (không dấu câu, từ đệm)", knowledge_base: "trích từ tài liệu" };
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
  ["Giọng nói", "Whisper large-v3 (Groq) / PhoWhisper của VinAI (faster-whisper) / Web Speech API: chuyển cuộc gọi thành văn bản tiếng Việt"],
  ["Xử lý dữ liệu", "Pandas, NumPy; đọc sao kê CSV/Excel/PDF (pdfplumber), ảnh giao dịch (Groq vision / EasyOCR)"],
  ["Ảnh AI / Deepfake", "Siêu dữ liệu C2PA/EXIF, ELA, phổ Fourier, mô hình Swin (Organika/sdxl-detector)"],
  ["Tra cứu", "Danh sách cảnh báo mẫu + báo cáo cộng đồng (SQLite/Supabase), RDAP tuổi tên miền, giải mã VietQR (EMVCo, CRC16) bằng OpenCV"],
  ["Bill chuyển khoản", "ELA, siêu dữ liệu, so số tiền bằng chữ với bằng số, mã giao dịch, thời gian, trạng thái (đọc ảnh bằng Groq vision / EasyOCR)"],
  ["Chatbot SAFE AI", "Groq LLM (gpt-oss / Llama 3.3) gọi các công cụ kiểm tra; không có khóa thì dùng luật + kho kiến thức; tự che OTP/mật khẩu"],
  ["Cơ sở dữ liệu", "Supabase (lịch sử kiểm tra, báo cáo cộng đồng – tùy chọn)"],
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
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {(["sms", "call"] as const).map((k) => m[k].data && (
                  <div key={k} className="rounded-xl border border-slate-200 p-3 text-xs text-slate-600">
                    <p className="font-semibold text-navy">Dữ liệu {k === "sms" ? "tin nhắn" : "cuộc gọi"}: {m[k].data!.total} mẫu</p>
                    <p>{m[k].data!.scam} lừa đảo · {m[k].data!.legit} bình thường</p>
                    {m[k].data!.by_source && <p>{Object.entries(m[k].data!.by_source!).map(([a, b]) => `${b} ${SRC[a] ?? a}`).join(" · ")}</p>}
                  </div>
                ))}
              </div>
              {m.realistic && (
                <div className="mt-3 rounded-xl border border-brand-200 bg-brand-50 p-3 text-xs text-slate-700">
                  <p className="font-semibold text-navy">Bộ kiểm thử kịch bản thực tế ({m.realistic.n} câu: {m.realistic.scam} lừa đảo, {m.realistic.legit} bình thường; bỏ {m.realistic.excluded_overlap} câu trùng tài liệu huấn luyện)</p>
                  <p>Chỉ mô hình ML: đúng {(m.realistic.ml_only.accuracy * 100).toFixed(0)}%, bắt được {(m.realistic.ml_only.recall * 100).toFixed(0)}% ca lừa đảo · Cả hệ thống (ML + luật + kịch bản): đúng {(m.realistic.system.accuracy * 100).toFixed(0)}%, bắt được {(m.realistic.system.recall * 100).toFixed(0)}%</p>
                  <p className="text-slate-500">{m.realistic.note}</p>
                </div>
              )}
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
                <span className="rounded bg-emerald-100 px-2 py-0.5 text-emerald-800">Rủi ro thấp {s.by_level.low ?? 0}</span>
                <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">Cần xác minh {s.by_level.medium ?? 0}</span>
                <span className="rounded bg-red-100 px-2 py-0.5 text-red-800">Rủi ro cao {s.by_level.high ?? 0}</span>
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
            <li><b className="text-navy">Tin nhắn / cuộc gọi:</b> 55% xác suất từ mô hình NLP + 45% điểm từ hơn 25 nhóm dấu hiệu (OTP, đe dọa, giả danh, giữ bí mật, cài app lạ, tống tiền, thuê tài khoản...). Khi nhiều dấu hiệu ghép thành một kịch bản lừa đảo đã biết (ví dụ giả công an + yêu cầu chuyển tiền) thì điểm không thấp hơn mức sàn của kịch bản đó.</li>
            <li><b className="text-navy">Đường link:</b> Random Forest trên 12 đặc trưng (đuôi tên miền, IP, link rút gọn, tên miền nhái, HTTPS...).</li>
            <li><b className="text-navy">Giao dịch:</b> 85% xác suất từ Random Forest + 15% nếu Isolation Forest phát hiện bất thường.</li>
            <li><b className="text-navy">Phân mức:</b> 0–24 Rủi ro thấp, 25–49 Rủi ro trung bình, 50–74 Rủi ro cao, 75–100 Rủi ro rất cao (R = Σ trọng số × mức độ S/4). Cảnh báo khẩn cấp khi có yêu cầu OTP/mật khẩu hoặc link phishing đã xác minh.</li>
            <li><b className="text-navy">Ảnh & hóa đơn:</b> ảnh không có nguồn gốc xác thực luôn ở mức tối thiểu “Cần xác minh”. Bill chấm theo 10 tiêu chí R01–R10; bill không bao giờ chứng minh tiền đã về, phải xem trong ứng dụng ngân hàng.</li>
            <li><b className="text-navy">Knowledge Base:</b> tài liệu trong thư mục knowledge/ được tự chia đoạn, tự phân loại theo công cụ (cuộc gọi, tin nhắn, ảnh, link…) và hiện ở mục “Kiến thức liên quan”.</li>
          </ul>
        </div>
      </div>

      <div className="mt-6 card p-6">
        <h2 className="text-lg font-bold text-navy">Mô hình bảo vệ 3 lớp</h2>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {[
            ["1", "Cơ sở dữ liệu", "Đối chiếu số điện thoại, số tài khoản, tên miền, trang mạng xã hội, email với danh sách cảnh báo. Bản demo dùng danh sách MẪU (dữ liệu giả lập), có thể thay bằng nguồn chính thức."],
            ["2", "AI phát hiện", "NLP + Machine Learning đọc nội dung tin nhắn, cuộc gọi, link, giao dịch, ảnh; luật nhận diện chiêu lừa; kiểm tra mã QR VietQR (CRC), bill chuyển khoản, tuổi tên miền."],
            ["3", "Cộng đồng báo cáo", "Người dùng gửi phản ánh. Phản ánh chưa xác minh chỉ nâng mức lên “Cần xác minh” (từ 3 phản ánh: “Rủi ro cao”), không bao giờ khẳng định ai là lừa đảo."],
          ].map(([n, t, d]) => (
            <div key={n} className="rounded-2xl border border-slate-200 p-4">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-600 text-sm font-bold text-white">{n}</span>
              <h3 className="mt-3 font-bold text-navy">{t}</h3>
              <p className="mt-1 text-sm text-slate-600">{d}</p>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
