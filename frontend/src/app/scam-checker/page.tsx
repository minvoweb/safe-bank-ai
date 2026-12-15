"use client";
import { useState } from "react";
import PageHeader, { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import ImageDrop from "@/components/ImageDrop";
import RiskResultView, { RiskBadge } from "@/components/RiskResult";
import { postJSON, type RiskResult } from "@/lib/api";

const SAMPLES = [
  {
    label: "Tin giả mạo ngân hàng",
    text: "[Vietcombank] Tài khoản của quý khách đã bị tạm khóa do đăng nhập bất thường. Vui lòng xác thực ngay tại http://vcb-xacthuc.xyz/login trong 24h để tránh bị phong tỏa.",
  },
  {
    label: "Trúng thưởng + OTP",
    text: "Chúc mừng quý khách đã trúng thưởng 10.000.000đ từ chương trình tri ân khách hàng. Nhận thưởng tại bit.ly/qua-tang và cung cấp mã OTP để xác nhận.",
  },
  {
    label: "Việc nhẹ lương cao",
    text: "Viec nhe luong cao, lam tai nha 2-3 tieng moi ngay, thu nhap 500k/ngay. Lien he Zalo 0912345678 de nhan nhiem vu.",
  },
  {
    label: "Tin OTP thật",
    text: "Mã OTP của bạn là 482913. Tuyệt đối KHÔNG cung cấp mã này cho bất kỳ ai, kể cả nhân viên ngân hàng.",
  },
  { label: "Tin nhắn bạn bè", text: "Chiều nay 3h họp nhóm ở thư viện nha mọi người, nhớ mang laptop." },
];

export default function ScamCheckerPage() {
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<RiskResult | null>(null);

  async function submit(e?: React.FormEvent, override?: string) {
    e?.preventDefault();
    setErr("");
    setLoading(true);
    try {
      setResult(await postJSON<RiskResult>("/api/scam-check", { text: override ?? text, url: url || null }));
    } catch (e) {
      setErr((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeader
        tag="Chức năng 1"
        title="AI Scam Checker"
        desc="Dán tin nhắn SMS, Zalo, Messenger, đường link hoặc ảnh chụp màn hình. Hệ thống phân tích theo kịch bản như với cuộc gọi: ai nhắn, yêu cầu gì, hứa gì, có thúc ép không, đối chiếu thư viện 20 kịch bản lừa đảo, rồi Risk Engine chấm điểm 0–100 theo trọng số công khai."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <label className="block">
            <span className="mb-2 block font-semibold text-slate-800">Nội dung tin nhắn</span>
            <textarea
              className="input min-h-[170px] resize-y"
              placeholder="Ví dụ: [Ngân hàng] Tài khoản của bạn bị khóa, vui lòng truy cập..."
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={5000}
            />
          </label>
          <ImageDrop ocr label="Hoặc dán (Ctrl+V) / kéo thả / tải ảnh chụp tin nhắn"
            hint="Chụp màn hình tin nhắn, sao chép ảnh rồi nhấn Ctrl+V ở trang này: hệ thống đọc chữ và phân tích luôn."
            onText={(t) => { setText(t); setUrl(""); submit(undefined, t); }} />
          <label className="block">
            <span className="mb-2 block font-semibold text-slate-800">
              Đường link <span className="font-normal text-slate-400">(tùy chọn)</span>
            </span>
            <input className="input" placeholder="https://..." value={url} onChange={(e) => setUrl(e.target.value)} />
          </label>
          <div>
            <p className="mb-2 text-sm text-slate-500">Thử nhanh với ví dụ:</p>
            <div className="flex flex-wrap gap-2">
              {SAMPLES.map((s) => (
                <button type="button" key={s.label} className="chip" onClick={() => { setText(s.text); setUrl(""); }}>
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || (!text.trim() && !url.trim())}>
            {loading && <Spinner />} {loading ? "AI đang phân tích..." : "Kiểm tra ngay"}
          </button>
        </form>

        {result ? (
          <RiskResultView
            result={result}
            extra={
              !!result.urls?.length && (
                <div>
                  <h3 className="mb-3 font-bold text-slate-900">Phân tích đường link</h3>
                  <div className="space-y-2">
                    {result.urls.map((u) => (
                      <div key={u.url} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3">
                        <code className="break-all text-sm text-slate-700">{u.url}</code>
                        <RiskBadge code={u.level_code as "low" | "medium" | "high"} label={u.level} />
                      </div>
                    ))}
                  </div>
                </div>
              )
            }
          />
        ) : (
          <EmptyResult text="Kết quả phân tích sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}
