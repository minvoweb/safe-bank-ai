"use client";
import { useState } from "react";
import PageHeader, { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import RiskResultView from "@/components/RiskResult";
import { postJSON, type RiskResult } from "@/lib/api";

const SAMPLES = [
  {
    label: "Giả danh nhân viên NH",
    caller: "0987654321",
    text: "Alo, em là nhân viên ngân hàng Techcombank. Tài khoản của anh đang có giao dịch bất thường 15 triệu, anh đọc giúp em mã OTP vừa gửi về điện thoại để em hủy giao dịch ngay, chỉ còn 5 phút thôi ạ.",
  },
  {
    label: "Giả danh công an",
    caller: "0362111222",
    text: "Tôi là cán bộ điều tra Công an quận 3. Anh có liên quan đến đường dây rửa tiền. Yêu cầu anh giữ bí mật, không được cúp máy và chuyển toàn bộ tiền vào tài khoản tạm giữ để xác minh.",
  },
  {
    label: "Cài app điều khiển",
    caller: "0909000111",
    text: "Bên em là tổng đài ngân hàng, hệ thống đang nâng cấp sinh trắc học nên anh chị cần cài ứng dụng từ đường link em gửi qua Zalo rồi cấp quyền điều khiển màn hình để em hỗ trợ.",
  },
  {
    label: "Tổng đài thật",
    caller: "1900545413",
    text: "Chào chị, em gọi từ ngân hàng khảo sát mức độ hài lòng về dịch vụ. Chị không cần cung cấp bất kỳ thông tin tài khoản hay mã OTP nào. Nếu cần hỗ trợ chị gọi tổng đài in sau thẻ ạ.",
  },
];

export default function TrustCheckPage() {
  const [text, setText] = useState("");
  const [caller, setCaller] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<RiskResult | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    setLoading(true);
    try {
      setResult(await postJSON<RiskResult>("/api/trust-check", { transcript: text, caller: caller || null }));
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
        tag="Chức năng 3"
        title="Trust Check – Kiểm tra cuộc gọi"
        desc="Nhập (hoặc ghi lại) nội dung người gọi nói với bạn. AI phân tích và cảnh báo nếu có dấu hiệu giả danh nhân viên ngân hàng, công an, cơ quan nhà nước."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <label className="block">
            <span className="mb-2 block font-semibold text-slate-800">
              Số điện thoại gọi đến <span className="font-normal text-slate-400">(tùy chọn)</span>
            </span>
            <input className="input" placeholder="VD: 0912 345 678" value={caller} onChange={(e) => setCaller(e.target.value)} />
          </label>
          <label className="block">
            <span className="mb-2 block font-semibold text-slate-800">Nội dung cuộc gọi</span>
            <textarea
              className="input min-h-[190px] resize-y"
              placeholder="Người gọi nói gì? Ví dụ: Em là nhân viên ngân hàng, anh đọc giúp em mã OTP..."
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={8000}
            />
          </label>
          <div>
            <p className="mb-2 text-sm text-slate-500">Thử nhanh với kịch bản:</p>
            <div className="flex flex-wrap gap-2">
              {SAMPLES.map((s) => (
                <button type="button" key={s.label} className="chip" onClick={() => { setText(s.text); setCaller(s.caller); }}>
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || text.trim().length < 3}>
            {loading && <Spinner />} {loading ? "AI đang phân tích..." : "Phân tích cuộc gọi"}
          </button>
          <p className="text-xs text-slate-500">
            Mẹo: Ngân hàng và cơ quan công an <b>không bao giờ</b> yêu cầu bạn đọc OTP, cài ứng dụng lạ hay chuyển tiền qua điện thoại.
          </p>
        </form>
        {result ? (
          <RiskResultView
            result={result}
            extra={
              result.impersonation_suspected && (
                <div className="rounded-xl border-2 border-red-300 bg-red-50 p-4 font-semibold text-red-800">
                  ⚠ Nghi vấn GIẢ DANH nhân viên ngân hàng / cơ quan chức năng
                </div>
              )
            }
          />
        ) : (
          <EmptyResult text="Kết quả đánh giá độ tin cậy cuộc gọi sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}
