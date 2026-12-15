"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import RiskResultView from "@/components/RiskResult";
import { postForm, postJSON, type RiskResult } from "@/lib/api";

const TABS = [
  { id: "phone", label: "📱 Số điện thoại" },
  { id: "account", label: "🏦 Số tài khoản" },
  { id: "qr", label: "🔳 Mã QR" },
  { id: "social", label: "👥 Mạng xã hội" },
  { id: "email", label: "✉️ Email" },
] as const;
type Tab = (typeof TABS)[number]["id"];

const QR_SAMPLES = [
  ["qr-hop-le-mau.png", "QR cửa hàng hợp lệ"],
  ["qr-dang-ngo-mau.png", "QR “nộp phí xác minh”"],
  ["qr-link-gia-mau.png", "QR dẫn tới web giả"],
];

export default function LookupTabs() {
  const params = useSearchParams();
  const router = useRouter();
  const initial = (TABS.find((t) => t.id === params.get("tab"))?.id ?? "phone") as Tab;
  const [tab, setTab] = useState<Tab>(initial);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<RiskResult | null>(null);

  const [phone, setPhone] = useState("");
  const [acc, setAcc] = useState({ account: "", bank: "", expected_name: "", shown_name: "" });
  const [qrFile, setQrFile] = useState<File | null>(null);
  const [qrText, setQrText] = useState("");
  const [qrName, setQrName] = useState("");
  const [social, setSocial] = useState("");
  const [page, setPage] = useState({ page_name: "", content: "", beneficiary: "" });
  const [mail, setMail] = useState({ sender: "", subject: "", body: "" });

  function switchTab(t: Tab) {
    setTab(t);
    setResult(null);
    setErr("");
    router.replace(`/tra-cuu?tab=${t}`, { scroll: false });
  }

  async function run(fn: () => Promise<RiskResult>) {
    setErr("");
    setLoading(true);
    try {
      setResult(await fn());
    } catch (e) {
      setErr((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (tab === "phone") run(() => postJSON("/api/check/phone", { phone }));
    if (tab === "account") run(() => postJSON("/api/check/account", acc));
    if (tab === "social") run(() => postJSON("/api/check/social", { link: social, ...page }));
    if (tab === "email") run(() => postJSON("/api/check/email", mail));
    if (tab === "qr") {
      const fd = new FormData();
      if (qrFile) fd.append("file", qrFile, qrFile.name);
      else fd.append("text", qrText);
      fd.append("expected_name", qrName);
      run(() => postForm("/api/check/qr", fd));
    }
  }

  async function sampleQr(name: string) {
    const blob = await (await fetch(`/mau/${name}`)).blob();
    setQrFile(new File([blob], name, { type: "image/png" }));
    setQrText("");
    setResult(null);
  }

  const input = "w-full rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

  return (
    <>
      <div className="mb-6 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => switchTab(t.id)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${tab === t.id ? "bg-brand-600 text-white shadow" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>
            {t.label}
          </button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          {tab === "phone" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Số điện thoại cần kiểm tra
                <input className={`${input} mt-1`} value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="VD: 0912 345 678 hoặc +84 912 345 678" required />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => setPhone("0123456789")}>Số có trong danh sách mẫu</button>
                <button type="button" className="chip" onClick={() => setPhone("+1 202 555 0100")}>Số quốc tế</button>
                <button type="button" className="chip" onClick={() => setPhone("0912345678")}>Số di động thường</button>
              </div>
            </>
          )}

          {tab === "account" && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-semibold text-slate-700">Số tài khoản
                  <input className={`${input} mt-1`} value={acc.account} onChange={(e) => setAcc({ ...acc, account: e.target.value })} placeholder="VD: 0001112223334" required />
                </label>
                <label className="block text-sm font-semibold text-slate-700">Ngân hàng (tùy chọn)
                  <input className={`${input} mt-1`} value={acc.bank} onChange={(e) => setAcc({ ...acc, bank: e.target.value })} placeholder="VD: MB Bank" />
                </label>
              </div>
              <label className="block text-sm font-semibold text-slate-700">Bạn nghĩ đang chuyển cho ai?
                <input className={`${input} mt-1`} value={acc.expected_name} onChange={(e) => setAcc({ ...acc, expected_name: e.target.value })} placeholder="VD: Công an phường, Shop Hoa Lan Anh, Nguyễn Văn An" />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Tên chủ tài khoản app ngân hàng hiển thị
                <input className={`${input} mt-1`} value={acc.shown_name} onChange={(e) => setAcc({ ...acc, shown_name: e.target.value })} placeholder="Nhập STK vào app ngân hàng, dừng ở bước xác nhận để xem tên" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => setAcc({ account: "0001112223334", bank: "MB Bank", expected_name: "", shown_name: "" })}>STK có trong danh sách mẫu</button>
                <button type="button" className="chip" onClick={() => setAcc({ account: "123456789", bank: "", expected_name: "Công an quận 3", shown_name: "TRAN THI MAI" })}>“Công an” nhưng tên cá nhân</button>
                <button type="button" className="chip" onClick={() => setAcc({ account: "123456789", bank: "", expected_name: "Nguyễn Văn An", shown_name: "NGUYEN VAN AN" })}>Tên khớp</button>
              </div>
            </>
          )}

          {tab === "qr" && (
            <>
              <label className="flex min-h-[160px] cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-4 text-center hover:border-brand-500 hover:bg-brand-50">
                <span className="text-3xl">🔳</span>
                <span className="font-semibold text-slate-800">{qrFile ? qrFile.name : "Tải ảnh mã QR (chụp hoặc ảnh màn hình)"}</span>
                <span className="text-xs text-slate-500">Hệ thống chỉ đọc mã, không thực hiện thanh toán</span>
                <input type="file" accept="image/*" className="hidden" onChange={(e) => { setQrFile(e.target.files?.[0] ?? null); setQrText(""); setResult(null); }} />
              </label>
              <div className="flex flex-wrap gap-2">
                {QR_SAMPLES.map(([f, l]) => <button key={f} type="button" className="chip" onClick={() => sampleQr(f)}>{l}</button>)}
              </div>
              <label className="block text-sm font-semibold text-slate-700">Hoặc dán nội dung mã QR
                <textarea className={`${input} mt-1 h-20 font-mono text-xs`} value={qrText} onChange={(e) => { setQrText(e.target.value); setQrFile(null); }} placeholder="000201010212..." />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Bạn định trả tiền cho ai? (tùy chọn)
                <input className={`${input} mt-1`} value={qrName} onChange={(e) => setQrName(e.target.value)} placeholder="VD: Cửa hàng mẫu" />
              </label>
            </>
          )}

          {tab === "social" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Link trang / tài khoản mạng xã hội
                <input className={`${input} mt-1`} value={social} onChange={(e) => setSocial(e.target.value)} placeholder="VD: facebook.com/... , t.me/... , zalo.me/..." required />
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-semibold text-slate-700">Tên trang (tùy chọn)
                  <input className={`${input} mt-1`} value={page.page_name} onChange={(e) => setPage({ ...page, page_name: e.target.value })} placeholder="Tên hiển thị của Fanpage" />
                </label>
                <label className="block text-sm font-semibold text-slate-700">Tên người nhận tiền (tùy chọn)
                  <input className={`${input} mt-1`} value={page.beneficiary} onChange={(e) => setPage({ ...page, beneficiary: e.target.value })} placeholder="Tên chủ tài khoản trang yêu cầu chuyển" />
                </label>
              </div>
              <label className="block text-sm font-semibold text-slate-700">Nội dung bài đăng / tin nhắn của trang (tùy chọn, nên có)
                <textarea className={`${input} mt-1 h-24`} value={page.content} onChange={(e) => setPage({ ...page, content: e.target.value })}
                  placeholder="Dán nội dung trang đăng hoặc nhắn cho bạn. Hệ thống không tự truy cập Facebook." />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => { setSocial("facebook.com/hotro.khachhang.nganhang24h"); setPage({ page_name: "", content: "", beneficiary: "" }); }}>Fanpage “hỗ trợ ngân hàng”</button>
                <button type="button" className="chip" onClick={() => { setSocial("facebook.com/hotrothuhoitien.vn"); setPage({ page_name: "Hỗ trợ thu hồi tiền bị lừa", content: "Cam kết lấy lại 100% tiền bị lừa. Chị đóng phí hồ sơ 2 triệu và gửi mã OTP để bên em xác minh tài khoản.", beneficiary: "" }); }}>Trang “lấy lại tiền bị lừa”</button>
                <button type="button" className="chip" onClick={() => { setSocial("facebook.com/shopgiaydep.sale"); setPage({ page_name: "Shop Giày Dép Sale", content: "Xả kho giảm 70% chỉ hôm nay, chuyển khoản trước giữ hàng gấp kẻo hết.", beneficiary: "NGUYEN VAN B" }); }}>Shop giá rẻ đòi cọc</button>
                <button type="button" className="chip" onClick={() => { setSocial("https://www.facebook.com/nguyen.van.an.1999"); setPage({ page_name: "", content: "", beneficiary: "" }); }}>Trang cá nhân</button>
              </div>
            </>
          )}

          {tab === "email" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Người gửi
                <input className={`${input} mt-1`} value={mail.sender} onChange={(e) => setMail({ ...mail, sender: e.target.value })} placeholder="VD: Vietcombank <thongbao@...>" required />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Tiêu đề
                <input className={`${input} mt-1`} value={mail.subject} onChange={(e) => setMail({ ...mail, subject: e.target.value })} />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Nội dung
                <textarea className={`${input} mt-1 h-28`} value={mail.body} onChange={(e) => setMail({ ...mail, body: e.target.value })} />
              </label>
              <button type="button" className="chip" onClick={() => setMail({ sender: "Vietcombank <thongbao.vcb@gmail.com>", subject: "Tài khoản của bạn sẽ bị khóa trong 24h", body: "Quý khách vui lòng xác thực thông tin ngay tại http://vcb-xacthuc.xyz/login để tránh bị khóa tài khoản." })}>Email giả danh ngân hàng</button>
            </>
          )}

          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || (tab === "qr" && !qrFile && !qrText.trim())}>
            {loading && <Spinner />} {loading ? "Đang tra cứu..." : "Kiểm tra"}
          </button>
          <p className="rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
            Danh sách cảnh báo trong bản demo là <b>dữ liệu mẫu, giả lập</b>. “Chưa có dữ liệu” không có nghĩa là an toàn tuyệt đối.
            Thấy dấu hiệu lừa đảo? <Link href="/bao-cao" className="font-semibold text-brand-600 underline">Gửi báo cáo cho cộng đồng</Link>.
          </p>
        </form>

        {result ? (
          <RiskResultView
            result={result}
            extra={(result as SocialExtra).breakdown ? <SocialPanel r={result as SocialExtra} /> : undefined}
          />
        ) : (
          <EmptyResult text="Kết quả tra cứu sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}

type SocialExtra = RiskResult & { points: number; breakdown: { group: string; points: number; evidence: string }[]; limits: string[] };

function SocialPanel({ r }: { r: SocialExtra }) {
  return (
    <div className="space-y-3">
      <div>
        <h3 className="mb-2 text-sm font-bold text-slate-900">Điểm sàng lọc Fanpage: {r.points}/100</h3>
        {r.breakdown.length ? (
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 text-sm">
            {r.breakdown.map((b) => (
              <li key={b.group} className="flex justify-between gap-3 px-3 py-2">
                <span>{b.group}{b.evidence && <span className="block text-xs text-slate-500">{b.evidence}</span>}</span>
                <b className="shrink-0 text-slate-800">+{b.points}</b>
              </li>
            ))}
          </ul>
        ) : (
          <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-600">Chưa thấy tín hiệu nào trong 6 nhóm G1–G6.</p>
        )}
      </div>
      <div className="rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
        <b>Độ tin cậy và giới hạn:</b>
        <ul className="mt-1 list-disc pl-4">{r.limits.map((l) => <li key={l}>{l}</li>)}</ul>
      </div>
    </div>
  );
}
