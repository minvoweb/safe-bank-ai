"use client";
import { useCallback, useEffect, useState } from "react";
import PageHeader, { ErrorBox } from "@/components/PageHeader";
import { API_URL, getJSON } from "@/lib/api";

type FileInfo = { file: string; title: string; chunks: number; domains: Record<string, number> };
type Status = {
  files: FileInfo[];
  total_chunks: number;
  by_domain: Record<string, number>;
  examples: number;
  loaded_at: string;
  errors: string[];
  admin_enabled: boolean;
};
type Retrain = { running: boolean; last: string | null; error: string | null; realistic?: { accuracy: number; recall: number } };
type Hit = { title: string; heading: string; source: string; text: string; score: number; domains: string[] };

async function adminFetch<T>(path: string, key: string, body?: BodyInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { method: "POST", headers: { "X-Admin-Key": key }, body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = (data as { detail?: unknown }).detail;
    throw new Error(typeof d === "string" ? d : `Lỗi ${res.status}`);
  }
  return data as T;
}

export default function AdminPage() {
  const [st, setSt] = useState<Status | null>(null);
  const [err, setErr] = useState("");
  const [key, setKey] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [rt, setRt] = useState<Retrain | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);

  const load = useCallback(() => {
    getJSON<Status>("/api/knowledge/status").then(setSt).catch((e) => setErr(String(e.message || e)));
    getJSON<Retrain>("/api/admin/retrain").then(setRt).catch(() => {});
  }, []);
  useEffect(load, [load]);

  useEffect(() => {
    if (!rt?.running) return;
    const t = setInterval(() => getJSON<Retrain>("/api/admin/retrain").then((r) => { setRt(r); if (!r.running) load(); }), 4000);
    return () => clearInterval(t);
  }, [rt?.running, load]);

  async function upload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setMsg(""); setErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await adminFetch<{ file: string; chunks: number; domains: Record<string, number>; examples: number }>("/api/admin/knowledge", key, fd);
      setMsg(`Đã thêm ${r.file}: ${r.chunks} đoạn, xếp vào ${Object.keys(r.domains).join(", ") || "Kiến thức chung"}. Có ${r.examples} câu mẫu để huấn luyện.`);
      setFile(null);
      load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function retrain() {
    setErr("");
    try { setRt(await adminFetch<Retrain>("/api/admin/retrain", key)); } catch (e) { setErr((e as Error).message); }
  }

  async function search(e: React.FormEvent) {
    e.preventDefault();
    if (!q.trim()) return;
    setHits(await getJSON<Hit[]>(`/api/knowledge/search?q=${encodeURIComponent(q)}&k=5`).catch(() => []));
  }

  return (
    <>
      <PageHeader
        tag="Quản trị"
        title="Kho kiến thức cho AI (Knowledge Base)"
        desc="Thêm tài liệu (PDF, Word, Markdown, TXT) để SAFE AI và các công cụ kiểm tra học thêm. Tài liệu được tự chia đoạn, tự phân loại theo công cụ (cuộc gọi, tin nhắn, ảnh, link, giao dịch…) và trích câu mẫu lừa đảo để huấn luyện lại mô hình."
      />
      {err && <ErrorBox msg={err} />}

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={upload} className="card space-y-3 p-6">
          <h2 className="text-lg font-bold text-navy">1. Thêm tài liệu</h2>
          {st && !st.admin_enabled && (
            <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Máy chủ chưa đặt biến môi trường <code>ADMIN_KEY</code> nên chưa tải lên được qua web. Vẫn có thể chép file vào thư mục <code>backend/knowledge/tai-lieu-them/</code>, hệ thống tự đọc lại.</p>
          )}
          <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Mã quản trị (ADMIN_KEY)" className="w-full rounded-xl border border-slate-300 px-4 py-2 text-sm" />
          <input type="file" accept=".pdf,.docx,.md,.txt,.jsonl" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm" />
          <button className="btn-primary px-5 py-2 text-sm" disabled={busy || !file || !key}>{busy ? "Đang đọc tài liệu…" : "Tải lên"}</button>
          {msg && <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{msg}</p>}
          <hr className="border-slate-100" />
          <h2 className="text-lg font-bold text-navy">2. Huấn luyện lại mô hình</h2>
          <p className="text-xs text-slate-500">Gộp câu mẫu trích từ tài liệu vào dữ liệu và huấn luyện lại (khoảng 1–2 phút). Phần “Kiến thức liên quan” cập nhật ngay, không cần bước này.</p>
          <button type="button" onClick={retrain} className="btn-primary px-5 py-2 text-sm" disabled={!key || rt?.running}>{rt?.running ? "Đang huấn luyện…" : "Huấn luyện lại"}</button>
          {rt && !rt.running && rt.last && <p className="text-xs text-slate-600">Lần huấn luyện gần nhất: {rt.last}{rt.realistic && ` · bộ kiểm thử thực tế: đúng ${(rt.realistic.accuracy * 100).toFixed(0)}%, bắt được ${(rt.realistic.recall * 100).toFixed(0)}% ca lừa đảo`}</p>}
          {rt?.error && <p className="text-xs text-red-600">Lỗi huấn luyện: {rt.error}</p>}
        </form>

        <div className="card p-6">
          <h2 className="text-lg font-bold text-navy">Tình trạng kho kiến thức</h2>
          {st ? (
            <>
              <p className="mt-2 text-sm text-slate-600">{st.files.length} tài liệu · {st.total_chunks} đoạn · {st.examples} câu mẫu huấn luyện · đọc lúc {st.loaded_at}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(st.by_domain).filter(([, n]) => n > 0).map(([d, n]) => (
                  <span key={d} className="rounded-md bg-brand-50 px-2 py-1 text-xs text-brand-700">{d}: {n}</span>
                ))}
              </div>
              <ul className="mt-4 max-h-80 divide-y divide-slate-100 overflow-y-auto text-sm">
                {st.files.map((f) => (
                  <li key={f.file} className="py-2">
                    <p className="font-medium text-slate-800">{f.title}</p>
                    <p className="text-xs text-slate-500">{f.file} · {f.chunks} đoạn · {Object.keys(f.domains).join(", ")}</p>
                  </li>
                ))}
              </ul>
              {!!st.errors.length && <p className="mt-2 text-xs text-red-600">Không đọc được: {st.errors.join("; ")}</p>}
            </>
          ) : <p className="mt-2 text-sm text-slate-500">Đang tải…</p>}
        </div>
      </div>

      <div className="card mt-6 p-6">
        <h2 className="text-lg font-bold text-navy">Thử tìm trong kho kiến thức</h2>
        <form onSubmit={search} className="mt-3 flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ví dụ: giả danh công an yêu cầu chuyển tiền" className="flex-1 rounded-xl border border-slate-300 px-4 py-2 text-sm" />
          <button className="btn-primary px-5 text-sm">Tìm</button>
        </form>
        {hits && (
          <ul className="mt-4 space-y-3">
            {hits.length === 0 && <li className="text-sm text-slate-500">Không có đoạn nào phù hợp.</li>}
            {hits.map((h, i) => (
              <li key={i} className="rounded-xl border border-slate-200 p-3 text-sm">
                <p className="font-semibold text-navy">{h.heading || h.title} <span className="text-xs font-normal text-slate-400">({h.source} · {h.score.toFixed(2)})</span></p>
                <p className="mt-1 line-clamp-4 whitespace-pre-wrap text-slate-600">{h.text}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
