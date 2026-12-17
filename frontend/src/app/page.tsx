import Link from "next/link";

const TOOLS = [
  { href: "/tra-cuu?tab=phone", icon: "📱", title: "Kiểm tra số điện thoại", desc: "Số lạ gọi đến, tự xưng ngân hàng, công an" },
  { href: "/tra-cuu?tab=account", icon: "🏦", title: "Kiểm tra số tài khoản", desc: "Trước khi chuyển tiền, so tên người nhận" },
  { href: "/scam-checker", icon: "🔗", title: "Kiểm tra link / tin nhắn", desc: "SMS, Zalo, email, lời mời đầu tư" },
  { href: "/tra-cuu?tab=qr", icon: "🔳", title: "Kiểm tra mã QR", desc: "Giải mã VietQR: ngân hàng, STK, số tiền" },
  { href: "/image-check?mode=bill", icon: "🧾", title: "Kiểm tra ảnh hóa đơn", desc: "Bill chuyển khoản giả, ảnh bị chỉnh sửa" },
  { href: "/fraud-detection", icon: "📊", title: "Kiểm tra giao dịch", desc: "Tải sao kê hoặc ảnh chụp giao dịch" },
  { href: "/trust-check", icon: "📞", title: "Kiểm tra cuộc gọi", desc: "Ghi âm hoặc nội dung cuộc gọi" },
  { href: "/image-check", icon: "🖼️", title: "Ảnh AI / Deepfake", desc: "Ảnh người thân “gặp nạn”, giấy tờ" },
  { href: "/tra-cuu?tab=social", icon: "👥", title: "Mạng xã hội & email", desc: "Fanpage “hỗ trợ ngân hàng”, email giả" },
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
            <b className="text-white"> Rủi ro thấp – Cần xác minh – Rủi ro cao</b> và hướng dẫn bạn cách phòng tránh.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/tra-cuu" className="btn bg-white text-navy hover:bg-slate-100">
              Tra cứu ngay
            </Link>
            <Link href="/safe-ai" className="btn border border-white/30 text-white hover:bg-white/10">
              Hỏi SAFE AI
            </Link>
          </div>
        </div>
      </section>

      <section>
        <h2 className="text-2xl font-extrabold text-navy">Bạn muốn kiểm tra điều gì?</h2>
        <p className="mt-1 text-slate-600">Kết quả có 3 mức: <b className="text-emerald-700">Rủi ro thấp</b> · <b className="text-amber-700">Cần xác minh</b> · <b className="text-red-700">Rủi ro cao</b>, kèm lý do và cách xử lý.</p>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {TOOLS.map((f) => (
            <Link key={f.href} href={f.href} className="card group flex items-center gap-4 p-5 transition hover:-translate-y-0.5 hover:border-brand-500 hover:shadow-lg">
              <div className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-brand-50 text-2xl">{f.icon}</div>
              <div>
                <h3 className="font-bold text-navy group-hover:text-brand-700">{f.title}</h3>
                <p className="text-sm text-slate-600">{f.desc}</p>
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-3">
        <Link href="/safe-ai" className="card group p-6 transition hover:border-brand-500 hover:shadow-lg lg:col-span-1">
          <div className="text-3xl">🤖</div>
          <h3 className="mt-3 font-bold text-navy">SAFE AI – Trợ lý an toàn giao dịch</h3>
          <p className="mt-1 text-sm text-slate-600">Kể tình huống bằng lời, SAFE AI đánh giá mức rủi ro và hướng dẫn từng bước. Không bao giờ hỏi OTP, mật khẩu.</p>
          <p className="mt-3 text-sm font-semibold text-brand-600 group-hover:underline">Trò chuyện ngay →</p>
        </Link>
        <Link href="/bao-cao" className="card group p-6 transition hover:border-brand-500 hover:shadow-lg">
          <div className="text-3xl">📣</div>
          <h3 className="mt-3 font-bold text-navy">Báo cáo lừa đảo</h3>
          <p className="mt-1 text-sm text-slate-600">Gửi số điện thoại, tài khoản, link đáng ngờ để cảnh báo cộng đồng.</p>
          <p className="mt-3 text-sm font-semibold text-brand-600 group-hover:underline">Gửi báo cáo →</p>
        </Link>
        <Link href="/game" className="card group p-6 transition hover:border-brand-500 hover:shadow-lg">
          <div className="text-3xl">🎮</div>
          <h3 className="mt-3 font-bold text-navy">Anti-Scam Game</h3>
          <p className="mt-1 text-sm text-slate-600">10 tình huống lừa đảo thực tế để luyện phản xạ tự vệ.</p>
          <p className="mt-3 text-sm font-semibold text-brand-600 group-hover:underline">Chơi thử →</p>
        </Link>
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
              ["Đánh giá rủi ro", "Rủi ro thấp – Cần xác minh – Rủi ro cao"],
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

      <section>
        <h2 className="text-2xl font-extrabold text-navy">Công nghệ sử dụng</h2>
        <p className="mt-1 text-slate-600">Các thành phần tạo nên SAFE BANK AI: giao diện, máy chủ, học máy, xử lý giọng nói, hình ảnh và nguồn tra cứu bên ngoài.</p>
        <a href="/so-do-cong-nghe.webp" target="_blank" rel="noopener" className="mx-auto mt-4 block w-full overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm sm:w-[70%]">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/so-do-cong-nghe.webp" width={1536} height={1024} loading="lazy" className="h-auto w-full"
            alt="Sơ đồ công nghệ SAFE BANK AI: Next.js, React, Tailwind, TypeScript (Vercel); Python, FastAPI (Render); học máy scikit-learn; Groq Whisper, PhoWhisper; Groq Vision, Community Forensics, Pillow, OpenCV; RDAP, crt.sh, OpenPhish, Google Safe Browsing, DNS, VietQR; chatbot Groq và kho tri thức; SQLite hoặc Supabase; GitHub; Claude Code" />
        </a>
        <p className="mt-2 text-center text-sm text-slate-500">Bấm vào ảnh để xem cỡ lớn.</p>
      </section>
    </div>
  );
}
