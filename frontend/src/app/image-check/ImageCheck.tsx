"use client";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { dropProps, usePastedImage } from "@/components/ImageDrop";
import PageHeader, { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import RiskResultView, { InfoTable } from "@/components/RiskResult";
import { postForm, type RiskResult } from "@/lib/api";

type ImageResult = Omit<RiskResult, "ml_probability"> & {
  ml_probability: number | null;
  model_used: string | null;
  model_note: string | null;
  metadata: Record<string, string>;
  metrics: Record<string, string | number>;
  ela_image: string;
  verdict: string;
  looks_like_document: boolean;
  vision: { ai_cues: string[]; edit_cues: string[]; assessment: string } | null;
  edit_verdict: { text: string; level: Lv };
  ai_verdict: { text: string; level: Lv };
  edit_checks: Check[];
  ai_checks: Check[];
  heatmap_image: string | null;
  elapsed_ms: number;
};
type Lv = "low" | "medium" | "high";
type Check = { code: string; name: string; status: string; detail: string };
const VERDICT_STYLE: Record<Lv, string> = { low: "border-emerald-200 bg-emerald-50", medium: "border-amber-200 bg-amber-50", high: "border-red-200 bg-red-50" };
const CHECK_STYLE: Record<string, string> = {
  "Có dấu hiệu": "bg-red-100 text-red-800", "Không thấy dấu hiệu": "bg-emerald-100 text-emerald-800",
  "Cần xem bằng mắt": "bg-amber-100 text-amber-800", "Không áp dụng / chưa kiểm tra": "bg-slate-100 text-slate-500",
};

function CheckTable({ title, rows }: { title: string; rows: Check[] }) {
  return (
    <div>
      <h3 className="mb-2 text-sm font-bold text-slate-900">{title}</h3>
      <div className="overflow-hidden rounded-xl border border-slate-200">
        <table className="w-full text-sm"><tbody>
          {rows.map((c) => (
            <tr key={c.code} className="border-b border-slate-100 last:border-0 align-top">
              <td className="px-2 py-2"><p className="font-medium text-slate-800">{c.name}</p><p className="text-xs text-slate-500">{c.detail}</p></td>
              <td className="px-3 py-2 text-right"><span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold ${CHECK_STYLE[c.status] ?? "bg-slate-100"}`}>{c.status}</span></td>
            </tr>
          ))}
        </tbody></table>
      </div>
    </div>
  );
}

type BillResult = RiskResult & {
  image: { metadata: Record<string, string>; metrics: Record<string, string | number>; ela_image: string };
  how_to_verify: string[];
  note: string;
  extracted: Record<string, string | null>;
  source: string;
  read_error: string | null;
  criteria: { code: string; name: string; status: string; note: string }[];
  questions: { q: string; a: string }[];
};

const STATUS_STYLE: Record<string, string> = {
  "Bất thường": "bg-red-100 text-red-800",
  "Cần kiểm tra": "bg-amber-100 text-amber-800",
  "Chưa xác minh": "bg-amber-100 text-amber-800",
  "Nhất quán": "bg-emerald-100 text-emerald-800",
  "Chưa thấy bất thường": "bg-emerald-50 text-emerald-700",
  "Chưa đủ dữ liệu": "bg-slate-100 text-slate-600",
};

const MODES = [
  { id: "ai", label: "🖼️ Ảnh AI / Deepfake" },
  { id: "bill", label: "🧾 Ảnh hóa đơn chuyển khoản" },
] as const;

export default function ImageCheck() {
  const params = useSearchParams();
  const [mode, setMode] = useState<"ai" | "bill">(params.get("mode") === "bill" ? "bill" : "ai");
  const [bill, setBill] = useState<BillResult | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<ImageResult | null>(null);

  const preview = useMemo(() => (file ? URL.createObjectURL(file) : ""), [file]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  async function loadSample(name = "anh-ai-mau.png") {
    const blob = await (await fetch(`/mau/${name}`)).blob();
    setFile(new File([blob], name, { type: name.endsWith(".jpg") ? "image/jpeg" : "image/png" }));
    setResult(null);
    setBill(null);
  }

  function switchMode(m: "ai" | "bill") {
    if (m === mode) return;
    setMode(m);
    setFile(null); // đổi chế độ thì bỏ ảnh và kết quả cũ, tránh hiểu nhầm kết quả của chế độ trước
    setResult(null);
    setBill(null);
    setErr("");
  }

  function takeFile(f: File) {
    setFile(f); setResult(null); setBill(null);
    submit(undefined, f);
  }
  usePastedImage(takeFile);

  async function submit(e?: React.FormEvent, f0?: File, forceMode?: "ai" | "bill") {
    e?.preventDefault();
    const file2 = f0 ?? file;
    if (!file2) return;
    const m = forceMode ?? mode;
    setErr("");
    setLoading(true);
    const fd = new FormData();
    fd.append("file", file2, file2.name);
    try {
      if (m === "bill") setBill(await postForm<BillResult>("/api/bill-check", fd));
      else setResult(await postForm<ImageResult>("/api/image-check", fd));
    } catch (e) {
      setErr((e as Error).message);
      setResult(null);
      setBill(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeader
        tag="Ảnh & hóa đơn"
        title={mode === "bill" ? "Kiểm tra ảnh hóa đơn chuyển khoản" : "Kiểm tra ảnh AI / Deepfake"}
        desc={mode === "bill"
          ? "Người mua gửi ảnh “chuyển khoản thành công”? Hệ thống tìm dấu hiệu bill giả: dấu vết chỉnh sửa (ELA, siêu dữ liệu), số tiền bằng chữ lệch bằng số, mã giao dịch sai định dạng, thời gian, trạng thái bất thường."
          : "Tải lên ảnh nghi ngờ (ảnh người thân 'gặp nạn', ảnh giấy tờ, ảnh đại diện...). Hệ thống phân tích siêu dữ liệu, dấu vết điểm ảnh và mô hình học sâu để tìm dấu hiệu ảnh do AI tạo ra hoặc bị chỉnh sửa."}
      />
      <div className="mb-6 flex flex-wrap gap-2">
        {MODES.map((m) => (
          <button key={m.id} onClick={() => switchMode(m.id)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${mode === m.id ? "bg-brand-600 text-white shadow" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>
            {m.label}
          </button>
        ))}
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <label {...dropProps(takeFile)} className="flex min-h-[260px] cursor-pointer flex-col items-center justify-center gap-2 overflow-hidden rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-4 text-center transition hover:border-brand-500 hover:bg-brand-50">
            {preview && file ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={preview} alt="Ảnh cần kiểm tra" className="max-h-72 rounded-xl object-contain" />
                <span className="text-xs text-slate-500">{file.name} · {(file.size / 1024 / 1024).toFixed(2)} MB · bấm để chọn ảnh khác</span>
              </>
            ) : (
              <>
                <span className="text-4xl">🖼️</span>
                <span className="font-semibold text-slate-800">Chọn ảnh cần kiểm tra</span>
                <span className="text-xs text-slate-500">JPG, PNG, WEBP · tối đa 15MB · kéo thả hoặc sao chép ảnh rồi nhấn Ctrl+V để dán (tự kiểm tra luôn)</span>
              </>
            )}
            <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden"
              onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); setBill(null); }} />
          </label>
          {mode === "ai" ? (
            <button type="button" className="chip" onClick={() => loadSample()}>Dùng ảnh AI mẫu</button>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button type="button" className="chip" onClick={() => loadSample("bill-gia-mau.jpg")}>Bill giả mẫu (đã sửa số tiền)</button>
              <button type="button" className="chip" onClick={() => loadSample("anh-giao-dich-mau.png")}>Bill thật mẫu</button>
            </div>
          )}
          {err && <ErrorBox msg={err} />}
          <button className="btn-primary w-full" disabled={loading || !file}>
            {loading && <Spinner />} {loading ? "Đang phân tích ảnh..." : mode === "bill" ? "Kiểm tra hóa đơn" : "Kiểm tra ảnh"}
          </button>
          {mode === "bill" ? (
            <div className="rounded-xl bg-amber-50 p-4 text-xs leading-relaxed text-amber-900">
              <b>Chỉ là cảnh báo:</b> bill giả làm tinh vi có thể không để lại dấu vết, bill thật cũng có thể bị đánh giá nhầm.
              Cách duy nhất chắc chắn: <b>mở app ngân hàng của bạn và kiểm tra số dư / lịch sử nhận tiền</b>. Không giao hàng chỉ vì nhìn thấy ảnh bill.
            </div>
          ) : (
            <div className="rounded-xl bg-amber-50 p-4 text-xs leading-relaxed text-amber-900">
            <b>Giới hạn:</b> chưa có công cụ nào phát hiện ảnh AI chính xác 100%. Ảnh gửi qua Zalo/Facebook bị nén và mất thông tin gốc;
            ảnh từ công cụ AI đời mới có thể qua mặt mô hình. Kết quả “Rủi ro thấp” không chứng minh ảnh là thật. Luôn xác minh qua kênh khác
            trước khi chuyển tiền.
          </div>
          )}
        </form>

        {mode === "bill" ? (
          bill ? (
            <RiskResultView
              result={{ ...bill, advice: bill.how_to_verify }}
              titles={{ low: "Chưa thấy dấu hiệu bill giả", medium: "Có dấu hiệu cần xác minh", high: "Nhiều dấu hiệu bill giả / chỉnh sửa" }}
              plain={{
                low: "Chưa thấy dấu hiệu bill bị sửa. Nhưng ảnh bill KHÔNG chứng minh tiền đã về: hãy mở app ngân hàng của bạn kiểm tra số dư trước khi giao hàng.",
                medium: "Bill có điểm cần kiểm tra. Chưa giao hàng, chưa trả lại tiền cho tới khi thấy tiền vào trong app ngân hàng của chính bạn.",
                high: "Bill có nhiều dấu hiệu bị sửa / làm giả. Không giao hàng, không chuyển lại tiền. Kiểm tra trong app ngân hàng của bạn.",
              }}
              extra={
                <>
                  <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
                    Nguồn đọc nội dung: <b>{bill.source}</b>
                    {bill.read_error && <> · {bill.read_error} (hiện chỉ kiểm tra dấu vết chỉnh sửa ảnh, chưa so số tiền bằng chữ / mã giao dịch).</>}
                  </p>
                  <div className="grid gap-2 sm:grid-cols-3">
                    {bill.questions.map((q) => (
                      <div key={q.q} className="rounded-xl border border-slate-200 p-3 text-sm">
                        <p className="text-xs font-semibold text-slate-500">{q.q}</p>
                        <p className="mt-1 font-semibold text-slate-800">{q.a}</p>
                      </div>
                    ))}
                  </div>
                  <div>
                    <h3 className="mb-2 text-sm font-bold text-slate-900">10 điểm kiểm tra trên hóa đơn</h3>
                    <div className="overflow-hidden rounded-xl border border-slate-200">
                      <table className="w-full text-sm">
                        <tbody>
                          {bill.criteria.map((c) => (
                            <tr key={c.code} className="border-b border-slate-100 last:border-0">
                              <td className="px-3 py-2 font-medium text-slate-800">{c.name}</td>
                              <td className="px-2 py-2"><span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold ${STATUS_STYLE[c.status] ?? "bg-slate-100"}`}>{c.status}</span></td>
                              <td className="px-3 py-2 text-xs text-slate-500">{c.note}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                  <InfoTable data={bill.extracted} title="Thông tin đọc được trên bill" />
                  <div className="grid gap-4 sm:grid-cols-2">
                    <figure>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={preview} alt="Ảnh bill" className="h-48 w-full rounded-xl bg-slate-100 object-contain" />
                      <figcaption className="mt-1 text-center text-xs text-slate-500">Ảnh gốc</figcaption>
                    </figure>
                    <figure>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={bill.image.ela_image} alt="Bản đồ ELA" className="h-48 w-full rounded-xl bg-black object-contain" />
                      <figcaption className="mt-1 text-center text-xs text-slate-500">Bản đồ ELA (vùng sáng lệch = nghi bị sửa)</figcaption>
                    </figure>
                  </div>
                  <InfoTable data={bill.image.metadata} title="Siêu dữ liệu ảnh" />
                  <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">⚠️ {bill.note}</p>
                </>
              }
            />
          ) : (
            <EmptyResult text="Kết quả kiểm tra hóa đơn sẽ hiển thị ở đây." />
          )
        ) : result ? (
          <RiskResultView
            result={{ ...result, ml_probability: result.ml_probability ?? undefined, rule_score: undefined }}
            titles={{ low: "Chưa thấy dấu hiệu ảnh AI", medium: "Có dấu hiệu nghi ngờ", high: "Nhiều khả năng là ảnh AI / chỉnh sửa" }}
            extra={
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className={`rounded-xl border p-3 text-sm ${VERDICT_STYLE[result.edit_verdict.level]}`}>
                    <p className="text-xs font-semibold text-slate-500">1. Ảnh có bị CHỈNH SỬA không?</p>
                    <p className="mt-1 font-bold text-slate-900">{result.edit_verdict.text}</p>
                  </div>
                  <div className={`rounded-xl border p-3 text-sm ${VERDICT_STYLE[result.ai_verdict.level]}`}>
                    <p className="text-xs font-semibold text-slate-500">2. Ảnh có do AI TẠO RA không?</p>
                    <p className="mt-1 font-bold text-slate-900">{result.ai_verdict.text}</p>
                  </div>
                </div>
                <p className="text-xs text-slate-500">Tổng kết: {result.verdict} · phân tích trong {(result.elapsed_ms / 1000).toFixed(1)} giây</p>
                <CheckTable title="Tiêu chí CHỈNH SỬA" rows={result.edit_checks} />
                <CheckTable title="Tiêu chí ẢNH AI" rows={result.ai_checks} />
                {result.looks_like_document && (
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm">
                    <span>Ảnh giống <b>hóa đơn / ảnh chụp màn hình giao dịch</b>. Kiểm tra thêm số tiền, mã giao dịch, bố cục theo 10 tiêu chí?</span>
                    <button type="button" className="btn-primary px-4 py-2 text-sm" onClick={() => { setMode("bill"); setResult(null); submit(undefined, undefined, "bill"); }}>
                      Kiểm tra như hóa đơn
                    </button>
                  </div>
                )}
                {result.model_note && (
                  <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
                    ℹ️ {result.model_note} Hiện chỉ phân tích bằng siêu dữ liệu và dấu vết điểm ảnh nên kết quả tối đa ở mức “Cần xác minh”
                    (trừ khi tìm thấy dấu vân tay AI trong file).
                  </p>
                )}
                <div className="grid gap-4 sm:grid-cols-2">
                  <figure>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={preview} alt="Ảnh gốc" className="h-40 w-full rounded-xl bg-slate-100 object-contain" />
                    <figcaption className="mt-1 text-center text-xs text-slate-500">Ảnh gốc</figcaption>
                  </figure>
                  <figure>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={result.heatmap_image ?? result.ela_image} alt="Bản đồ vùng nghi chỉnh sửa" className="h-40 w-full rounded-xl bg-black object-contain" />
                    <figcaption className="mt-1 text-center text-xs text-slate-500">Bản đồ: vàng = mức nén (ELA), đỏ = vùng lệch hẳn phần còn lại, cần xem kỹ</figcaption>
                  </figure>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <h3 className="mb-2 text-sm font-bold text-slate-900">Siêu dữ liệu</h3>
                    <dl className="space-y-1 text-xs">
                      {Object.entries(result.metadata).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                          <dt className="text-slate-500">{k}</dt><dd className="text-right font-medium text-slate-800">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                  <div>
                    <h3 className="mb-2 text-sm font-bold text-slate-900">Chỉ số pháp y ảnh</h3>
                    <dl className="space-y-1 text-xs">
                      {Object.entries(result.metrics).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                          <dt className="text-slate-500">{k}</dt><dd className="font-mono text-slate-800">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                </div>
              </>
            }
          />
        ) : (
          <EmptyResult text="Kết quả phân tích ảnh sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}
