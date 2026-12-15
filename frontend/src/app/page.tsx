import Link from "next/link";

const FEATURES = [
  { href: "/scam-checker", icon: "💬", title: "AI Scam Checker", desc: "Phân tích tin nhắn, đường link có dấu hiệu lừa đảo bằng NLP và Machine Learning." },
  { href: "/fraud-detection", icon: "📊", title: "Fraud Detection", desc: "Phát hiện giao dịch tài chính bất thường với Random Forest và Isolation Forest." },
  { href: "/trust-check", icon: "📞", title: "Trust Check", desc: "Phân tích nội dung cuộc gọi, cảnh báo giả danh nhân viên ngân hàng, công an." },
  { href: "/game", icon: "🎮", title: "Anti-Scam Game", desc: "Mô phỏng tình huống lừa đảo thực tế để nâng cao nhận thức và kỹ năng tự vệ." },
];

const THREATS = [
  "Giả danh nhân viên ngân hàng xin mã OTP",
  "Tin nhắn, đường link giả mạo",
  "Lừa chuyển tiền, chiếm đoạt tài khoản",
  "Deepfake giả mạo khuôn mặt, giọng nói",
  "Giao dịch tài chính bất thường",
];

export default function Home() {
  return (
    <div className="space-y-16">
      <section className="relative overflow-hidden rounded-3xl bg-navy px-6 py-14 text-white sm:px-12 sm:py-20">
        <div className="absolute -right-20 -top-20 h-72 w-72 rounded-full bg-brand-500/30 blur-3xl" />
        <div className="absolute -bottom-24 left-1/3 h-72 w-72 rounded-full bg-emerald-500/20 blur-3xl" />
        <div className="relative max-w-3xl">
          <span className="rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider">
            Trợ lý an toàn số trong ngân hàng
          </span>
          <h1 className="mt-5 text-4xl font-extrabold leading-tight sm:text-5xl">
            Kiểm tra rủi ro <span className="text-emerald-300">trước khi</span> bạn bấm link, nghe máy hay chuyển tiền.
          </h1>
          <p className="mt-5 text-lg text-slate-300">
            SAFE BANK AI ứng dụng Machine Learning và xử lý ngôn ngữ tự nhiên để phát hiện dấu hiệu lừa đảo, đánh giá mức độ rủi ro
            <b className="text-white"> Thấp – Trung bình – Cao</b> và hướng dẫn bạn cách phòng tránh.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/scam-checker" className="btn bg-white text-navy hover:bg-slate-100">
              Kiểm tra tin nhắn ngay
            </Link>
            <Link href="/game" className="btn border border-white/30 text-white hover:bg-white/10">
              Chơi Anti-Scam Game
            </Link>
          </div>
        </div>
      </section>

      <section>
        <h2 className="text-2xl font-extrabold text-navy">4 chức năng chính</h2>
        <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <Link key={f.href} href={f.href} className="card group p-6 transition hover:-translate-y-1 hover:border-brand-500 hover:shadow-lg">
              <div className="mb-4 grid h-12 w-12 place-items-center rounded-xl bg-brand-50 text-2xl">{f.icon}</div>
              <h3 className="font-bold text-navy">{f.title}</h3>
              <p className="mt-2 text-sm text-slate-600">{f.desc}</p>
              <p className="mt-4 text-sm font-semibold text-brand-600 group-hover:underline">Dùng thử →</p>
            </Link>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6 sm:p-8">
          <h2 className="text-xl font-extrabold text-navy">Vấn đề</h2>
          <p className="mt-2 text-slate-600">Khách hàng ngân hàng số đối mặt với nhiều hình thức lừa đảo trực tuyến ngày càng tinh vi:</p>
          <ul className="mt-4 space-y-2">
            {THREATS.map((t) => (
              <li key={t} className="flex gap-2 text-slate-700">
                <span className="text-red-500">⚠</span>
                {t}
              </li>
            ))}
          </ul>
        </div>
        <div className="card p-6 sm:p-8">
          <h2 className="text-xl font-extrabold text-navy">Quy trình hoạt động</h2>
          <ol className="mt-4 space-y-3">
            {[
              ["Người dùng", "Nhập tin nhắn, đường link, nội dung cuộc gọi hoặc dữ liệu giao dịch"],
              ["Tiếp nhận & xử lý", "Chuẩn hóa văn bản (bỏ dấu, tách từ), trích xuất đặc trưng"],
              ["AI phân tích", "Machine Learning – NLP – Phân tích dữ liệu"],
              ["Đánh giá rủi ro", "Thấp – Trung bình – Cao"],
              ["Cảnh báo & đề xuất", "Giải thích dấu hiệu đáng ngờ, hướng dẫn phòng tránh"],
            ].map(([t, d], i) => (
              <li key={t} className="flex gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-600 text-sm font-bold text-white">{i + 1}</span>
                <span>
                  <b className="text-navy">{t}</b>
                  <span className="block text-sm text-slate-600">{d}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </div>
  );
}
