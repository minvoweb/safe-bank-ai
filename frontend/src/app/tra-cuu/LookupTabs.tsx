"use client";
import OtpNotice from "@/components/OtpNotice";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import ImageDrop from "@/components/ImageDrop";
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

const RE_PHONE = /(?:\+?84|0)[\s.-]?\d{2,3}[\s.-]?\d{3}[\s.-]?\d{3,4}|\b1[89]00[\s.]?\d{4,6}\b/;
const RE_URL = /https?:\/\/[^\s"'<>]+|\b(?:[a-z0-9-]+\.)+(?:com|vn|net|org|xyz|top|vip|info|online|site|shop|club|cc|me|io|link)(?:\/[^\s"'<>]*)?/i;
const RE_MAIL = /[\w.+-]+@(?:[\w-]+\.)+[\w-]+/;

/** Tìm số tài khoản: dãy 6–19 chữ số (cho phép dấu cách) không phải số điện thoại. */
function findAccount(t: string) {
  const runs = (t.match(/\d[\d ]{4,24}\d/g) || []).map((x) => x.replace(/\s/g, "")).filter((x) => x.length >= 6 && x.length <= 19);
  return runs.find((x) => !/^0[35789]\d{8}$/.test(x)) || runs[0] || "";
}

const SAMPLE_EML = `Return-Path: <bounce@mailer-xyz.ru>
Authentication-Results: mx.google.com;
       spf=fail smtp.mailfrom=bounce@mailer-xyz.ru;
       dkim=none;
       dmarc=fail (p=REJECT) header.from=vietcombank.com.vn
Received: from mailer-xyz.ru (unknown [1.2.3.4]) by mx.google.com
From: "Vietcombank" <no-reply@vietcombank.com.vn>
Reply-To: hotro.vcb@gmail.com
Subject: Tai khoan cua quy khach bi tam khoa
Content-Type: text/html; charset=utf-8

<p>Tài khoản của quý khách bị tạm khóa. Vui lòng đăng nhập và nhập mã OTP tại <a href="http://vcb-xacthuc.xyz/login">https://vietcombank.com.vn</a> trong 24h.</p>`;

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
  const [acc, setAcc] = useState({ account: "", bank: "", expected_name: "", shown_name: "", note: "" });
  const [qrFile, setQrFile] = useState<File | null>(null);
  const [qrText, setQrText] = useState("");
  const [qrName, setQrName] = useState("");
  const [qrAmount, setQrAmount] = useState("");
  const [officialSite, setOfficialSite] = useState("");
  const [mailMode, setMailMode] = useState<"raw" | "fields">("raw");
  const [rawMail, setRawMail] = useState("");
  const [eml, setEml] = useState<File | null>(null);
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
    if (tab === "email" && mailMode === "raw") {
      const fd = new FormData();
      if (eml) fd.append("file", eml, eml.name);
      else fd.append("raw", rawMail);
      run(() => postForm("/api/check/email-raw", fd));
      return;
    }
    if (tab === "social") {
      if (shot) {
        const fd = new FormData();
        fd.append("file", shot, shot.name);
        fd.append("link", social);
        Object.entries(page).forEach(([k, v]) => fd.append(k, v));
        fd.append("official_site", officialSite);
        run(() => postForm("/api/check/social-image", fd));
      } else run(() => postJSON("/api/check/social", { link: social, ...page, official_site: officialSite }));
    }
    if (tab === "email") run(() => postJSON("/api/check/email", mail));
    if (tab === "qr") {
      const fd = new FormData();
      if (qrFile) fd.append("file", qrFile, qrFile.name);
      else fd.append("text", qrText);
      fd.append("expected_name", qrName);
      fd.append("expected_amount", qrAmount);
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
          <OtpNotice />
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
              <ImageDrop ocr label="Hoặc dán / tải ảnh chụp màn hình cuộc gọi, tin nhắn" onText={(t) => {
                const p = (t.match(RE_PHONE) || [""])[0].replace(/[\s.-]/g, "");
                const ctx = t.slice(0, 3000);
                if (p) setPhone(p);
                setPhoneCtx(ctx);
                if (p) run(() => postJSON("/api/check/phone", { phone: p, context: ctx }));
              }} />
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
              <label className="block text-sm font-semibold text-slate-700">Lý do / nội dung chuyển khoản (tùy chọn)
                <input className={`${input} mt-1`} value={acc.note} onChange={(e) => setAcc({ ...acc, note: e.target.value })} placeholder="VD: nộp phí nhận thưởng, đặt cọc, trả tiền hàng" />
              </label>
              <ImageDrop ocr label="Hoặc dán / tải ảnh chụp (tin nhắn có STK, màn hình xác nhận chuyển khoản)" onText={(t) => {
                const a = findAccount(t);
                const next = { ...acc, account: a || acc.account, note: acc.note || t.slice(0, 300) };
                setAcc(next);
                if (next.account) run(() => postJSON("/api/check/account", next));
              }} />
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => setAcc({ account: "0001112223334", bank: "MB Bank", expected_name: "", shown_name: "", note: "" })}>STK có trong danh sách mẫu</button>
                <button type="button" className="chip" onClick={() => setAcc({ account: "123456789", bank: "", expected_name: "Công an quận 3", shown_name: "TRAN THI MAI", note: "" })}>“Công an” nhưng tên cá nhân</button>
                <button type="button" className="chip" onClick={() => setAcc({ account: "123456789", bank: "", expected_name: "Nguyễn Văn An", shown_name: "NGUYEN VAN AN", note: "" })}>Tên khớp</button>
              </div>
              <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">Tra <b>tên thụ hưởng</b> chỉ làm được qua dịch vụ được ngân hàng/NAPAS cấp phép (bản demo chưa kết nối). Cách chắc chắn nhất: nhập STK vào app ngân hàng, dừng ở bước xác nhận để xem tên rồi điền vào ô trên.</p>
            </>
          )}

          {tab === "qr" && (
            <>
              <ImageDrop label={qrFile ? `Ảnh mã QR: ${qrFile.name}` : "Tải / dán (Ctrl+V) / kéo thả ảnh mã QR"} hint="Hệ thống chỉ đọc mã, không thực hiện thanh toán. Dán ảnh là tự kiểm tra luôn."
                onFile={(f) => {
                  setQrFile(f); setQrText(""); setResult(null);
                  const fd = new FormData();
                  fd.append("file", f, f.name); fd.append("expected_name", qrName); fd.append("expected_amount", qrAmount);
                  run(() => postForm("/api/check/qr", fd));
                }} />
              <div className="flex flex-wrap gap-2">
                {QR_SAMPLES.map(([f, l]) => <button key={f} type="button" className="chip" onClick={() => sampleQr(f)}>{l}</button>)}
              </div>
              <label className="block text-sm font-semibold text-slate-700">Hoặc dán nội dung mã QR
                <textarea className={`${input} mt-1 h-20 font-mono text-xs`} value={qrText} onChange={(e) => { setQrText(e.target.value); setQrFile(null); }} placeholder="000201010212..." />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Bạn định trả tiền cho ai? (tùy chọn)
                <input className={`${input} mt-1`} value={qrName} onChange={(e) => setQrName(e.target.value)} placeholder="VD: Cửa hàng mẫu" />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Số tiền bạn định trả (tùy chọn)
                <input className={`${input} mt-1`} inputMode="numeric" value={qrAmount} onChange={(e) => setQrAmount(e.target.value)} placeholder="VD: 45000" />
              </label>
            </>
          )}

          {tab === "website" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Địa chỉ website cần kiểm tra
                <input className={`${input} mt-1`} value={site} onChange={(e) => setSite(e.target.value)} placeholder="VD: vietcombank-xacthuc.top hoặc https://..." required />
              </label>
              <ImageDrop ocr label="Hoặc dán / tải ảnh chụp có đường link" onText={(t) => {
                const u = (t.match(RE_URL) || [""])[0];
                if (u) { setSite(u); run(() => postJSON("/api/check/website", { url: u })); }
                else setErr("Không thấy đường link nào trong ảnh.");
              }} />
              <div className="flex flex-wrap gap-2">
                <button type="button" className="chip" onClick={() => setSite("vietcombank.com.vn")}>Website ngân hàng thật</button>
                <button type="button" className="chip" onClick={() => setSite("vietcombank-xacthuc.top")}>Tên miền nhái ngân hàng</button>
              </div>
              <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">Hệ thống tra <b>ngày đăng ký tên miền</b> (RDAP; tên miền .vn dùng nhật ký chứng chỉ SSL công khai), <b>chứng chỉ SSL</b> (ai cấp, cấp khi nào),
                <b> chuyển hướng</b>, <b>danh tiếng</b> (Google Safe Browsing nếu có cấu hình khóa, danh sách phishing OpenPhish) và <b>đọc nội dung trang</b>: có ô đòi OTP, mật khẩu, số thẻ không, có nhái thương hiệu ngân hàng không. Hệ thống chỉ đọc trang, không nhập gì vào trang.</p>
            </>
          )}

          {tab === "social" && (
            <>
              <label className="block text-sm font-semibold text-slate-700">Link trang / tài khoản mạng xã hội
                <input className={`${input} mt-1`} value={social} onChange={(e) => setSocial(e.target.value)} placeholder="VD: facebook.com/... , t.me/... , zalo.me/..." required={!shot} />
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-semibold text-slate-700">Tên trang (tùy chọn)
                  <input className={`${input} mt-1`} value={page.page_name} onChange={(e) => setPage({ ...page, page_name: e.target.value })} placeholder="Tên hiển thị của Fanpage" />
                </label>
                <label className="block text-sm font-semibold text-slate-700">Tên người nhận tiền (tùy chọn)
                  <input className={`${input} mt-1`} value={page.beneficiary} onChange={(e) => setPage({ ...page, beneficiary: e.target.value })} placeholder="Tên chủ tài khoản trang yêu cầu chuyển" />
                </label>
              </div>
              <label className="block text-sm font-semibold text-slate-700">Website chính thức của tổ chức (tùy chọn, để đối chiếu link)
                <input className={`${input} mt-1`} value={officialSite} onChange={(e) => setOfficialSite(e.target.value)} placeholder="VD: vietcombank.com.vn" />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Nội dung bài đăng / tin nhắn của trang (tùy chọn, nên có)
                <textarea className={`${input} mt-1 h-24`} value={page.content} onChange={(e) => setPage({ ...page, content: e.target.value })}
                  placeholder="Dán vài bài đăng / tin nhắn của trang. Hệ thống cũng thử đọc phần công khai của trang, nhưng Facebook thường chặn." />
              </label>
              <ImageDrop label={shot ? `Ảnh trang: ${shot.name}` : "Hoặc tải / dán (Ctrl+V) / kéo thả ảnh chụp trang, bài đăng"}
                hint="Facebook thường chặn đọc khi chưa đăng nhập: ảnh chụp giúp AI đọc được nội dung. Dán ảnh là tự kiểm tra luôn."
                onFile={(f) => {
                  setShot(f);
                  const fd = new FormData();
                  fd.append("file", f, f.name); fd.append("link", social);
                  Object.entries(page).forEach(([k, v]) => fd.append(k, v));
                  fd.append("official_site", officialSite);
                  run(() => postForm("/api/check/social-image", fd));
                }} />
              {shot && <button type="button" className="text-xs text-red-600" onClick={() => setShot(null)}>Bỏ ảnh</button>}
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
              <div className="flex gap-2 text-sm">
                <button type="button" onClick={() => setMailMode("raw")} className={`rounded-lg px-3 py-1.5 font-semibold ${mailMode === "raw" ? "bg-navy text-white" : "bg-slate-100 text-slate-700"}`}>Header gốc / file .eml (chính xác nhất)</button>
                <button type="button" onClick={() => setMailMode("fields")} className={`rounded-lg px-3 py-1.5 font-semibold ${mailMode === "fields" ? "bg-navy text-white" : "bg-slate-100 text-slate-700"}`}>Nhập tay / ảnh chụp</button>
              </div>
              {mailMode === "raw" ? (
                <>
                  <label className="block text-sm font-semibold text-slate-700">Dán header gốc (hoặc toàn bộ thư gốc)
                    <textarea className={`${input} mt-1 h-40 font-mono text-xs`} value={rawMail} onChange={(e) => { setRawMail(e.target.value); setEml(null); }}
                      placeholder={"Gmail: mở thư → ⋮ → Hiển thị bản gốc → Sao chép vào khay nhớ tạm\nOutlook: … → Xem → Xem chi tiết thư\n\nAuthentication-Results: ...\nFrom: ...\nSubject: ..."} />
                  </label>
                  <label className="flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-3 text-sm hover:border-brand-500">
                    <span className="text-2xl">📧</span>
                    <span className="flex-1"><b>{eml ? eml.name : "Hoặc tải file .eml (Gmail: ⋮ → Tải thư xuống)"}</b>
                      <span className="block text-xs text-slate-500">Có đủ thư gốc thì hệ thống tự kiểm thêm chữ ký DKIM</span></span>
                    <input type="file" accept=".eml,message/rfc822,text/plain" className="hidden" onChange={(e) => { setEml(e.target.files?.[0] ?? null); }} />
                  </label>
                  <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">Hệ thống đọc kết quả <b>SPF / DKIM / DMARC</b> do máy chủ nhận thư ghi trong header, tra bản ghi SPF/DMARC qua DNS,
                    so <b>From / Reply-To / Return-Path</b>, kiểm tra link (chữ hiển thị khác link thật) và nội dung. Không dán mật khẩu, mã OTP của bạn.</p>
                  <button type="button" className="chip" onClick={() => { setEml(null); setRawMail(SAMPLE_EML); }}>Thư giả mạo mẫu (DMARC thất bại)</button>
                </>
              ) : (
                <>
                  <ImageDrop ocr label="Dán / tải ảnh chụp email" onText={(t) => {
                    const m = (t.match(RE_MAIL) || [""])[0];
                    const next = { sender: m || mail.sender || "(không rõ)", subject: mail.subject, body: t.slice(0, 8000) };
                    setMail(next);
                    run(() => postJSON("/api/check/email", next));
                  }} />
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
                  <p className="text-xs text-slate-500">Chỉ nhập tay thì không kiểm được SPF/DKIM/DMARC của thư cụ thể (địa chỉ người gửi có thể bị giả mạo).</p>
                </>
              )}
            </>
          )}

          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || (tab === "qr" && !qrFile && !qrText.trim()) || (tab === "email" && mailMode === "raw" && !eml && !rawMail.trim())}>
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
  points: number; breakdown: { group: string; points: number; evidence: string }[]; transparency_guide?: string[];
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
      {!!r.transparency_guide?.length && (
        <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-3 text-sm">
          <h3 className="font-bold text-navy">Tự xác minh chủ sở hữu Trang (Facebook không có API công khai cho việc này)</h3>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-xs text-slate-700">{r.transparency_guide.map((x) => <li key={x}>{x}</li>)}</ol>
        </div>
      )}
      {r.breakdown.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-bold text-slate-900">Nhóm dấu hiệu theo hồ sơ nhận diện Fanpage (G1–G6)</h3>
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 text-sm">
            {r.breakdown.map((b) => (
              <li key={b.group} className="px-3 py-2">{b.group}{b.evidence && <span className="block text-xs text-slate-500">{b.evidence}</span>}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
