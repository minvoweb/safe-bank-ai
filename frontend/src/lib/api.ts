export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type Signal = { message: string; evidence?: string };
export type UrlResult = { url: string; score: number; level: string; level_code: string; reasons: string[]; safe: string[] };
export type RiskResult = {
  module: string;
  score: number;
  level: string;
  level_code: "low" | "medium" | "high";
  ml_probability?: number;
  rule_score?: number;
  signals: Signal[];
  safe_signals?: string[];
  keywords?: string[];
  urls?: UrlResult[];
  advice: string[];
  impersonation_suspected?: boolean;
  anomaly?: boolean;
  feature_importance?: Record<string, number>;
  info?: Record<string, unknown>;
  db?: { value: string; verified: number; community: number };
  scenarios?: string[];
  labels?: string[];
  scenario_label?: string | null;
  knowledge?: KnowledgeHit[];
  intent?: Intent | null;
  legacy_score?: number;
  risk?: RiskBlock;
  verification?: Verification | null;
  confidence?: Confidence;
  evidence?: { id: string; checked_at: string; items: EvidenceItem[] };
  limits?: string[];
  report_history?: { time?: string; category?: string; content?: string; evidence?: string }[];
};

export type RiskRow = {
  id: string; label: string; weight: number; s: number | null; s_label: string; points: number | null;
  evidence: string[]; notes: string[]; sources: string[];
};
export type RiskBlock = {
  object: string; object_title: string; weights_origin: string; formula: string; score: number; score_max: number;
  coverage: number; rows: RiskRow[]; level: string; level_code: "low" | "medium" | "high"; band: string;
  insufficient_data: boolean; emergency: string[]; note: string;
  formula_score?: number; floor?: { score: number; reasons: string[]; note: string } | null;
};
export type VStatus = "verified" | "unverified" | "suspicious" | "unknown";
export type Dim = { status: VStatus; label: string; note: string };
export type Verification = { valid: Dim; ownership: Dim; safety: Dim; overall: { status: VStatus; label: string }; summary: string };
export type Confidence = { level: string; score: number; reason: string; note: string };
export type EvidenceItem = { criterion: string; s: number; finding: string; quote: string; source: string; tier: string; tier_label: string; updated_at: string };

export type IntentMatch = {
  id: string; title: string; fit: number | null; complete: boolean; category: string;
  stages: string[]; key_points: string[]; handling: string[]; sources: string[];
};
export type Intent = {
  engine: string; score: number; reasoning: string; evidence: string[]; matches: IntentMatch[];
  elements: { code: string; group: string; group_vi: string; label: string; evidence: string }[];
  assessment?: string; confidence?: string; actor?: string;
};

export type KnowledgeHit = { title: string; source: string; text: string };

export async function postJSON<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(
      "Không kết nối được máy chủ AI. Kiểm tra backend đã chạy chưa (nếu dùng Render bản miễn phí, lần đầu có thể mất ~50 giây để khởi động)."
    );
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const d = (data as { detail?: unknown }).detail;
    throw new Error(typeof d === "string" ? d : "Dữ liệu nhập chưa hợp lệ, vui lòng kiểm tra lại.");
  }
  return res.json() as Promise<T>;
}

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Lỗi tải dữ liệu");
  return res.json() as Promise<T>;
}

export type AudioResult = RiskResult & {
  transcript: string;
  segments: { start: number; end: number; text: string }[];
  audio_duration: number;
  transcribe_seconds: number;
  whisper_model: string;
};

export async function postForm<T>(path: string, form: FormData): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method: "POST", body: form });
  } catch {
    throw new Error("Không kết nối được máy chủ AI. Kiểm tra backend đã chạy chưa.");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const d = (data as { detail?: unknown }).detail;
    throw new Error(typeof d === "string" ? d : "Không xử lý được file đã gửi.");
  }
  return res.json() as Promise<T>;
}

export type RiskConfig = {
  levels: { max: number; label: string; code: string; meaning: string }[];
  objects: Record<string, { title: string; origin: string; criteria: { id: string; label: string; weight: number }[] }>;
};

/** Ảnh chụp màn hình → chữ (OCR / AI thị giác ở máy chủ). */
export async function ocrImage(file: File): Promise<{ text: string; reader: string }> {
  const fd = new FormData();
  fd.append("file", file);
  return postForm<{ text: string; reader: string }>("/api/ocr", fd);
}
