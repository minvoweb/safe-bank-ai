"use client";
import { useEffect, useRef, useState } from "react";
import { ocrImage } from "@/lib/api";

/** Lấy file ảnh từ sự kiện dán (Ctrl+V) – ảnh chụp màn hình đã sao chép. */
export function imageFromClipboard(e: ClipboardEvent | React.ClipboardEvent): File | null {
  const items = e.clipboardData?.items;
  if (!items) return null;
  for (const it of Array.from(items)) {
    if (it.kind === "file" && it.type.startsWith("image/")) {
      const f = it.getAsFile();
      if (f) return new File([f], f.name && f.name !== "image.png" ? f.name : `anh-dan-${Date.now()}.png`, { type: f.type });
    }
  }
  return null;
}

/**
 * Ô nhận ảnh chụp màn hình: bấm chọn file, kéo thả, hoặc dán Ctrl+V ở bất kỳ đâu trên trang.
 * - onFile: nhận file ảnh (vd mã QR, ảnh cần soi).
 * - ocr=true: tự đọc chữ trong ảnh rồi gọi onText (vd tin nhắn, cuộc gọi, email).
 */
export default function ImageDrop({
  onFile, onText, ocr = false, label = "Ảnh chụp màn hình", hint, compact = false, testId,
}: {
  onFile?: (f: File) => void;
  onText?: (text: string, reader: string, f: File) => void;
  ocr?: boolean;
  label?: string;
  hint?: string;
  compact?: boolean;
  testId?: string;
}) {
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const ref = useRef<HTMLInputElement>(null);
  const handler = useRef<(f: File) => void>(() => {});

  async function handle(f: File) {
    if (!f.type.startsWith("image/")) {
      setMsg("Chỉ nhận file ảnh (PNG, JPG, WEBP...).");
      return;
    }
    setPreview((old) => {
      if (old) URL.revokeObjectURL(old);
      return URL.createObjectURL(f);
    });
    setMsg(`Đã nhận ảnh: ${f.name}`);
    onFile?.(f);
    if (ocr && onText) {
      setBusy(true);
      setMsg("Đang đọc chữ trong ảnh...");
      try {
        const r = await ocrImage(f);
        setMsg(`Đã đọc chữ trong ảnh (${r.reader}). Kiểm tra lại nội dung bên dưới nếu cần.`);
        onText(r.text, r.reader, f);
      } catch (e) {
        setMsg((e as Error).message);
      } finally {
        setBusy(false);
      }
    }
  }
  useEffect(() => {
    handler.current = handle;
  });

  useEffect(() => {
    function onPaste(e: ClipboardEvent) {
      const f = imageFromClipboard(e);
      if (f) {
        e.preventDefault();
        handler.current(f);
      }
    }
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, []);

  return (
    <div
      data-testid={testId ?? "image-drop"}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        const f = e.dataTransfer.files?.[0];
        if (f) handle(f);
      }}
      onClick={() => ref.current?.click()}
      className={`flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed p-3 text-sm transition ${
        drag ? "border-brand-500 bg-brand-50" : "border-slate-300 hover:border-brand-400 hover:bg-slate-50"
      } ${compact ? "" : "min-h-[72px]"}`}
    >
      {preview ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={preview} alt="Ảnh đã chọn" className="h-14 w-14 rounded-lg object-cover ring-1 ring-slate-200" />
      ) : (
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-lg bg-slate-100 text-xl">🖼️</span>
      )}
      <span className="min-w-0">
        <span className="block font-semibold text-slate-800">{busy ? "Đang đọc ảnh..." : label}</span>
        <span className="block text-xs text-slate-500">
          {msg || hint || "Bấm để chọn, kéo thả ảnh vào đây, hoặc sao chép ảnh rồi nhấn Ctrl+V (⌘+V) để dán."}
        </span>
      </span>
      <input ref={ref} type="file" accept="image/*" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) handle(f); e.target.value = ""; }} />
    </div>
  );
}

/** Nhận ảnh dán Ctrl+V ở bất kỳ đâu trên trang (cho các ô tải file sẵn có). */
export function usePastedImage(cb: (f: File) => void) {
  const ref = useRef(cb);
  useEffect(() => {
    ref.current = cb;
  });
  useEffect(() => {
    function onPaste(e: ClipboardEvent) {
      const f = imageFromClipboard(e);
      if (f) {
        e.preventDefault();
        ref.current(f);
      }
    }
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, []);
}

/** Thuộc tính kéo thả file cho một ô tải lên. */
export function dropProps(cb: (f: File) => void) {
  return {
    onDragOver: (e: React.DragEvent) => e.preventDefault(),
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      const f = e.dataTransfer.files?.[0];
      if (f) cb(f);
    },
  };
}
