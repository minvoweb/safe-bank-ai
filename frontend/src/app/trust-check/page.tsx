"use client";
import OtpNotice from "@/components/OtpNotice";
import { useEffect, useRef, useState } from "react";
import PageHeader, { EmptyResult, ErrorBox, Spinner } from "@/components/PageHeader";
import RiskResultView from "@/components/RiskResult";
import ImageDrop from "@/components/ImageDrop";
import { postForm, postJSON, type AudioResult, type RiskResult } from "@/lib/api";

type SpeechRecResult = { isFinal: boolean; 0: { transcript: string } };
type SpeechRec = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((ev: { resultIndex: number; results: ArrayLike<SpeechRecResult> }) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
};
declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRec;
    webkitSpeechRecognition?: new () => SpeechRec;
  }
}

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
  const [result, setResult] = useState<RiskResult | AudioResult | null>(null);
  const [mode, setMode] = useState<"text" | "file" | "mic">("text");
  const [file, setFile] = useState<File | null>(null);
  const [recording, setRecording] = useState(false);
  const [recSec, setRecSec] = useState(0);
  const recRef = useRef<MediaRecorder | null>(null);
  const srRef = useRef<SpeechRec | null>(null);
  const finalRef = useRef("");
  const [live, setLive] = useState("");
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => {
    if (timerRef.current) clearInterval(timerRef.current);
    if (srRef.current) { srRef.current.onend = null; srRef.current.stop(); }
  }, []);

  async function run(job: () => Promise<RiskResult | AudioResult>) {
    setErr("");
    setLoading(true);
    try {
      setResult(await job());
    } catch (e) {
      setErr((e as Error).message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  function sendAudio(blob: Blob, name: string) {
    const fd = new FormData();
    fd.append("file", blob, name);
    if (caller) fd.append("caller", caller);
    return run(async () => {
      const r = await postForm<AudioResult>("/api/trust-check/audio", fd);
      setText(r.transcript);
      return r;
    });
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (mode === "file") {
      if (file) await sendAudio(file, file.name);
      return;
    }
    await run(() => postJSON<RiskResult>("/api/trust-check", { transcript: text, caller: caller || null }));
  }

  function analyzeText(t: string) {
    setText(t);
    if (t.trim().length < 3) {
      setErr("Chưa nghe được lời nói nào. Hãy nói gần micro hơn và thử lại.");
      return;
    }
    run(() => postJSON<RiskResult>("/api/trust-check", { transcript: t, caller: caller || null }));
  }

  async function startRec() {
    setErr("");
    setLive("");
    finalRef.current = "";
    // Ưu tiên nhận dạng trực tiếp của trình duyệt (Chrome/Edge): hiện chữ ngay khi đang nói
    const SR = typeof window !== "undefined" ? (window.SpeechRecognition || window.webkitSpeechRecognition) : undefined;
    if (SR) {
      const sr = new SR();
      sr.lang = "vi-VN";
      sr.continuous = true;
      sr.interimResults = true;
      sr.onresult = (ev) => {
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const r = ev.results[i];
          if (r.isFinal) finalRef.current += r[0].transcript.trim() + " ";
          else interim += r[0].transcript;
        }
        setLive((finalRef.current + interim).trim());
      };
      sr.onerror = (ev) => {
        if (ev.error === "not-allowed") setErr("Trình duyệt chưa được phép dùng micro. Bấm biểu tượng ổ khóa trên thanh địa chỉ để cho phép.");
        else if (ev.error === "network") setErr("Nhận dạng trực tiếp cần Internet. Hãy dùng tab Tải ghi âm nếu đang offline.");
      };
      sr.onend = () => {
        // Chrome tự dừng khi im lặng lâu; nếu người dùng chưa bấm dừng thì nghe tiếp
        if (srRef.current === sr) {
          try { sr.start(); } catch { /* bỏ qua */ }
        }
      };
      srRef.current = sr;
      sr.start();
      setRecording(true);
      setRecSec(0);
      timerRef.current = setInterval(() => setRecSec((x) => x + 1), 1000);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (ev) => chunks.push(ev.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const type = rec.mimeType || "audio/webm";
        sendAudio(new Blob(chunks, { type }), type.includes("mp4") ? "ghi-am.m4a" : "ghi-am.webm");
      };
      rec.start();
      recRef.current = rec;
      setRecording(true);
      setRecSec(0);
      timerRef.current = setInterval(() => setRecSec((x) => x + 1), 1000);
    } catch {
      setErr("Không mở được micro. Hãy cho phép trình duyệt dùng micro (trang phải chạy trên localhost hoặc https).");
    }
  }

  function stopRec() {
    const sr = srRef.current;
    if (sr) {
      srRef.current = null;
      sr.onend = null;
      sr.stop();
      setRecording(false);
      if (timerRef.current) clearInterval(timerRef.current);
      // chờ một nhịp để nhận nốt câu cuối
      setTimeout(() => analyzeText(finalRef.current.trim() || live), 600);
      return;
    }
    recRef.current?.stop();
    setRecording(false);
    if (timerRef.current) clearInterval(timerRef.current);
  }

  const audio = result && "transcript" in result ? result : null;
  const canSubmit = mode === "text" ? text.trim().length >= 3 : mode === "file" ? !!file : false;

  return (
    <>
      <PageHeader
        tag="Chức năng 3"
        title="Trust Check – Kiểm tra cuộc gọi"
        desc="Nhập nội dung, tải file ghi âm hoặc ghi âm trực tiếp cuộc gọi. AI phân tích và cảnh báo nếu có dấu hiệu giả danh nhân viên ngân hàng, công an, cơ quan nhà nước."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={submit} className="card space-y-4 p-6">
          <label className="block">
            <span className="mb-2 block font-semibold text-slate-800">
              Số điện thoại gọi đến <span className="font-normal text-slate-400">(tùy chọn)</span>
            </span>
            <input className="input" placeholder="VD: 0912 345 678" value={caller} onChange={(e) => setCaller(e.target.value)} />
          </label>
          <div className="grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1 text-sm font-semibold">
            {([["text", "✍️ Nhập nội dung"], ["file", "📁 Tải ghi âm"], ["mic", "🎙️ Ghi âm trực tiếp"]] as const).map(([k, l]) => (
              <button type="button" key={k} onClick={() => setMode(k)}
                className={`rounded-lg px-2 py-2 transition ${mode === k ? "bg-white text-brand-700 shadow" : "text-slate-600 hover:text-slate-900"}`}>
                {l}
              </button>
            ))}
          </div>

          {mode === "text" && (
            <>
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
              <OtpNotice />
              <ImageDrop ocr label="Hoặc dán / tải ảnh chụp màn hình (tin nhắn Zalo, lịch sử cuộc gọi, phụ đề...)"
                onText={(t) => analyzeText(t)} />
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
            </>
          )}

          {mode === "file" && (
            <label className="flex min-h-[190px] cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center transition hover:border-brand-500 hover:bg-brand-50">
              <span className="text-4xl">🎧</span>
              {file ? (
                <>
                  <span className="font-semibold text-slate-800">{file.name}</span>
                  <span className="text-xs text-slate-500">{(file.size / 1024 / 1024).toFixed(2)} MB · bấm để chọn file khác</span>
                </>
              ) : (
                <>
                  <span className="font-semibold text-slate-800">Chọn file ghi âm cuộc gọi</span>
                  <span className="text-xs text-slate-500">mp3, m4a, wav, ogg, aac, amr... tối đa 25MB, 10 phút</span>
                </>
              )}
              <input type="file" accept="audio/*,video/mp4,.m4a,.amr,.3gp,.opus" className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
          )}

          {mode === "mic" && (
            <div className="flex min-h-[190px] flex-col items-center justify-center gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-6 text-center">
              {recording ? (
                <>
                  <span className="relative flex h-16 w-16 items-center justify-center">
                    <span className="absolute h-full w-full animate-ping rounded-full bg-red-400 opacity-60" />
                    <span className="relative h-10 w-10 rounded-full bg-red-600" />
                  </span>
                  <span className="font-mono text-lg font-bold text-red-700">
                    {String(Math.floor(recSec / 60)).padStart(2, "0")}:{String(recSec % 60).padStart(2, "0")}
                  </span>
                  {live && (
                    <p className="max-h-32 w-full overflow-y-auto rounded-xl bg-white p-3 text-left text-sm text-slate-800 shadow-inner">{live}</p>
                  )}
                  <button type="button" className="btn bg-red-600 text-white hover:bg-red-700" onClick={stopRec}>
                    ⏹ Dừng và phân tích
                  </button>
                </>
              ) : (
                <>
                  <p className="text-sm text-slate-600">
                    Bật loa ngoài cuộc gọi (hoặc phát lại đoạn ghi âm) gần micro máy tính, rồi bấm ghi âm. Trên Chrome/Edge, chữ sẽ hiện ngay khi đang nói.
                  </p>
                  <button type="button" className="btn-primary" onClick={startRec} disabled={loading}>
                    🎙️ Bắt đầu ghi âm
                  </button>
                </>
              )}
            </div>
          )}
          {err && <ErrorBox msg={err} />}
          {loading && mode !== "text" && (
            <p className="rounded-xl bg-brand-50 p-3 text-sm text-brand-700">
              Đang chuyển giọng nói thành văn bản... Nếu là lần đầu chạy trên máy, có thể phải chờ tải mô hình nhận dạng giọng nói (vài phút).
            </p>
          )}
          {mode !== "mic" && (
            <button className="btn-primary w-full" disabled={loading || !canSubmit}>
              {loading && <Spinner />} {loading ? "AI đang phân tích..." : mode === "file" ? "Tải lên và phân tích" : "Phân tích cuộc gọi"}
            </button>
          )}
          <p className="text-xs text-slate-500">
            Mẹo: Ngân hàng và cơ quan công an <b>không bao giờ</b> yêu cầu bạn đọc OTP, cài ứng dụng lạ hay chuyển tiền qua điện thoại.
          </p>
        </form>
        {result ? (
          <RiskResultView
            result={result}
            extra={
              <>
                {result.impersonation_suspected && (
                  <div className="rounded-xl border-2 border-red-300 bg-red-50 p-4 font-semibold text-red-800">
                    ⚠ Nghi vấn GIẢ DANH nhân viên ngân hàng / cơ quan chức năng
                  </div>
                )}
                {audio && (
                  <div>
                    <h3 className="mb-2 font-bold text-slate-900">Nội dung AI nghe được từ ghi âm</h3>
                    <div className="max-h-56 space-y-1 overflow-y-auto rounded-xl bg-slate-50 p-4 text-sm text-slate-800">
                      {audio.segments.length
                        ? audio.segments.map((sg, i) => (
                            <p key={i}>
                              <span className="mr-2 font-mono text-xs text-slate-400">
                                {Math.floor(sg.start / 60)}:{String(Math.floor(sg.start % 60)).padStart(2, "0")}
                              </span>
                              {sg.text}
                            </p>
                          ))
                        : audio.transcript}
                    </div>
                    <p className="mt-2 text-xs text-slate-500">
                      Ghi âm dài {audio.audio_duration}s · chuyển thành văn bản trong {audio.transcribe_seconds}s (mô hình {audio.whisper_model}).
                      Nếu AI nghe sai, chuyển sang tab “Nhập nội dung” để sửa rồi phân tích lại.
                    </p>
                  </div>
                )}
              </>
            }
          />
        ) : (
          <EmptyResult text="Kết quả đánh giá độ tin cậy cuộc gọi sẽ hiển thị ở đây." />
        )}
      </div>
    </>
  );
}
