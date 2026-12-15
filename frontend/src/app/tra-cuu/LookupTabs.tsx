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
  { id: "website", label: "🌐 Website" },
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
  const [phoneCtx, setPhoneCtx] = useState("");
  const [site, setSite] = useState("");
  const [shot, setShot] = useState<File | null>(null);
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
    if (tab === "phone") run(() => postJSON("/api/check/phone", { phone, context: phoneCtx }));
    if (tab === "website") run(() => postJSON("/api/check/website", { url: site }));
    if (tab === "account") run(() => postJSON("/api/check/account", acc));
    if (tab === "social") {
      if (shot) {
        const fd = new FormData();
        fd.append("file", shot, shot.name);
        fd.append("link", social);
        Object.entries(page).forEach(([k, v]) => fd.append(k, v));
        run(() => postForm("/api/check/social-image", fd));
      } else run(() => postJSON("/api/check/social", { link: social, ...page }));
    }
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
                <button type="button" className="chip" onClick={() => { setPhone("0912345678"); setPhoneCtx(""); }}>Số di động thường</button>
                <button type="button" className="chip" onClick={() => { setPhone("1900545413"); setPhoneCtx("Hiện số tổng đài, bảo tôi đọc mã OTP để hủy giao dịch lạ"); }}>Hiện số tổng đài nhưng xin OTP</button>
                <button type="button" className="chip" onClick={() => { setPhone("0899123456"); setPhoneCtx("Xưng công an quận, bảo tôi chuyển tiền vào tài khoản tạm giữ"); }}>Số di động xưng công an</button>
              </div>
              <label className="block text-sm font-semibold text-slate-700">Người gọi nói gì? (tùy chọn, giúp đánh giá chính xác hơn)
                <textarea className={`${input} mt-1 h-20`} value={phoneCtx} onChange={(e) => setPhoneCtx(e.target.value)} placeholder="VD: tự xưng nhân viên ngân hàng, yêu cầu đọc mã vừa gửi về máy" />
              </label>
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

          {tab === "website" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Địa chỉ website cần kiểm tra
                <input className={`${input} mt-1`} value={site} onChange={(e) => setSite(e.target.value)} placeholder="VD: vietcombank-xacthuc.top hoặc https://..." required />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => setSite("vietcombank.com.vn")}>Website ngân hàng thật</button>
                <button type="button" className="chip" onClick={() => setSite("vietcombank-xacthuc.top")}>Tên miền nhái ngân hàng</button>
              </div>
              <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">Hệ thống tra <b>ngày đăng ký tên miền</b> (RDAP; tên miền .vn dùng nhật ký chứng chỉ SSL công khai), <b>chứng chỉ SSL</b> (ai cấp, cấp khi nào),
                <b> chuyển hướng</b> và <b>đọc nội dung trang</b>: có ô đòi OTP, mật khẩu, số thẻ không, có nhái thương hiệu ngân hàng không. Hệ thống chỉ đọc trang, không nhập gì vào trang.</p>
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
                  placeholder="Dán vài bài đăng / tin nhắn của trang. Hệ thống cũng thử đọc phần công khai của trang, nhưng Facebook thường chặn." />
              </label>
              <label className="flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-3 text-sm hover:border-brand-500">
                <span className="text-2xl">🖼️</span>
                <span className="flex-1"><b>{shot ? shot.name : "Hoặc tải ảnh chụp màn hình trang / bài đăng"}</b>
                  <span className="block text-xs text-slate-500">Facebook thường chặn đọc khi chưa đăng nhập: ảnh chụp giúp AI đọc được nội dung</span></span>
                {shot && <button type="button" className="text-xs text-red-600" onClick={(e) => { e.preventDefault(); setShot(null); }}>Bỏ ảnh</button>}
                <input type="file" accept="image/*" className="hidden" onChange={(e) => setShot(e.target.files?.[0] ?? null)} />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => { setSocial("facebook.com/dautu.thongminh.vn"); setPage({ page_name: "Đầu tư thông minh", content: "Tham gia nhóm kín của chuyên gia, lãi 5% mỗi ngày. Nạp tối thiểu 2 triệu. Rút tiền trong 5 phút. Cam kết hoàn vốn 100%. Hôm qua anh Hùng lãi 30 triệu. Inbox để được hướng dẫn qua Telegram.", beneficiary: "" }); }}>Trang “đầu tư” nói toàn chuyện tiền</button>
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
            extra={(result as SocialExtra).breakdown ? <SocialPanel r={result as SocialExtra} />
              : (result as PhoneExtra).self_check ? <PhonePanel r={result as PhoneExtra} /> : undefined}
          />
        ) : (
          <EmptyResult text="Kết quả tra cứu sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}

type SocialExtra = RiskResult & {
  points: number; breakdown: { group: string; points: number; evidence: string }[]; limits: string[];
  topic_profile?: { sentences: number; money_sentences: number; money_ratio: number; topics: { topic: string; count: number; example: string }[] } | null;
  image_text?: string; image_reader?: string;
};
type PhoneExtra = RiskResult & { self_check: string[] };

function PhonePanel({ r }: { r: PhoneExtra }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 text-sm">
      <h3 className="font-bold text-slate-900">Tra “chính chủ” và tự xác minh</h3>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-600">{r.self_check.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

function SocialPanel({ r }: { r: SocialExtra }) {
  const tp = r.topic_profile;
  return (
    <div className="space-y-3">
      {tp && (
        <div className="rounded-xl border border-slate-200 p-3 text-sm">
          <h3 className="font-bold text-slate-900">Trang hay nói về điều gì? ({tp.money_sentences}/{tp.sentences} câu liên quan tới tiền)</h3>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full bg-amber-500" style={{ width: `${Math.round(tp.money_ratio * 100)}%` }} /></div>
          <ul className="mt-2 space-y-1">
            {tp.topics.sort((a, b) => b.count - a.count).map((t) => (
              <li key={t.topic} className="text-xs text-slate-700"><b>{t.topic}</b>: {t.count} câu{t.example && <span className="block italic text-slate-500">“{t.example}”</span>}</li>
            ))}
          </ul>
        </div>
      )}
      {r.image_text && (
        <details className="rounded-xl border border-slate-200 p-3 text-xs">
          <summary className="cursor-pointer font-semibold text-slate-700">Chữ đọc được từ ảnh ({r.image_reader})</summary>
          <p className="mt-2 whitespace-pre-wrap text-slate-600">{r.image_text}</p>
        </details>
      )}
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
