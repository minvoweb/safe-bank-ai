"""
SAFE TRANSFER – AI Knowledge Base + RAG (Retrieval-Augmented Generation).

- Kiến thức nằm trong thư mục backend/knowledge/ (kể cả thư mục con). Hỗ trợ .md, .txt, .pdf, .docx, .jsonl.
  Muốn AI học thêm: chép file vào knowledge/tai-lieu-them/ (hoặc tải lên ở trang Quản trị). Hệ thống tự
  phát hiện file mới/đã sửa và nạp lại ở lần tra cứu kế tiếp, không cần khởi động lại.
- Mỗi tài liệu được chia thành các đoạn theo tiêu đề, rồi TỰ PHÂN LOẠI vào từng mảng kiến thức
  (cuộc gọi, tin nhắn, link, ảnh/hóa đơn, QR, số điện thoại, tài khoản, giao dịch, mạng xã hội, chung).
  Mỗi công cụ kiểm tra chỉ lấy kiến thức thuộc mảng của mình; chatbot SAFE AI lấy từ mọi mảng.
- Tìm kiếm: TF-IDF (n-gram ký tự + từ) trên văn bản đã bỏ dấu → chạy được trên máy yếu, không cần tải mô hình.
  Có thể thay bằng embeddings + Supabase Vector khi triển khai thật.
- Trích "tin nhắn / cuộc gọi mẫu" trong tài liệu (câu trong ngoặc kép ở đoạn có chữ "mẫu") làm dữ liệu huấn luyện bổ sung
  cho mô hình tin nhắn và cuộc gọi (data/kb_examples.jsonl, dùng khi chạy lại huấn luyện).
"""
from __future__ import annotations

import io
import json
import os
import re
import threading
import time

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .features import TEXT_RULES, match_text_rules, normalize_text

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB_DIR = os.path.join(BASE, "knowledge")
UPLOAD_DIR = os.path.join(KB_DIR, "tai-lieu-them")
EXAMPLES_PATH = os.path.join(BASE, "data", "kb_examples.jsonl")
EXTS = (".md", ".txt", ".pdf", ".docx", ".jsonl")

DOMAINS = {
    "call": ("Cuộc gọi / ghi âm", ["cuoc goi", "goi dien", "video call", "giong noi", "deepvoice", "deepfake", "cup may", "alo", "nghe may", "ghi am"]),
    "message": ("Tin nhắn / email", ["tin nhan", "sms", "brandname", "email", "nhan tin", "zalo", "messenger", "noi dung"]),
    "link": ("Website / đường link", ["link", "duong dan", "website", "ten mien", "domain", "https", "phishing", "dang nhap", "trang web"]),
    "image": ("Ảnh / hóa đơn", ["hoa don", "bien lai", "bill", "anh chup", "hinh anh", "metadata", "chinh sua", "font", "ocr", "deepfake", "anh ai"]),
    "qr": ("Mã QR", ["ma qr", "qr code", "quet ma", "vietqr", "dan de"]),
    "phone": ("Số điện thoại", ["so dien thoai", "dau so", "thue bao", "sim", "tong dai", "hotline", "1900"]),
    "account": ("Tài khoản ngân hàng", ["so tai khoan", "tai khoan nhan", "nguoi thu huong", "chu tai khoan", "tai khoan ca nhan", "stk"]),
    "transaction": ("Giao dịch / chuyển tiền", ["chuyen tien", "chuyen khoan", "giao dich", "sao ke", "so du", "nap tien", "rut tien", "phi"]),
    "social": ("Mạng xã hội / Fanpage", ["fanpage", "facebook", "trang", "mang xa hoi", "tiktok", "telegram", "nhom kin", "quang cao", "tich xanh"]),
}
DOMAIN_LABELS = {k: v[0] for k, v in DOMAINS.items()} | {"general": "Kiến thức chung"}

_lock = threading.Lock()
_state: dict = {"sig": None, "chunks": [], "vec": None, "mat": None, "loaded_at": None, "errors": []}


# ---------------------------------------------------------------------------
# Đọc file
# ---------------------------------------------------------------------------
def read_file(path_or_bytes, name: str) -> str:
    raw = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, "rb").read()
    ext = os.path.splitext(name)[1].lower()
    if ext == ".pdf":
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        # bỏ dòng chân trang lặp lại kiểu "... | Trang 3/10"
        return re.sub(r"(?m)^.*\|\s*Trang \d+/\d+\s*$", "", text)
    if ext == ".docx":
        import docx
        d = docx.Document(io.BytesIO(raw))
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    return raw.decode("utf-8", errors="ignore")


def _frontmatter(text: str) -> tuple[dict, str]:
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        text = text[m.end():]
    if "domains" in meta:
        meta["domains"] = [d.strip() for d in meta["domains"].strip("[]").split(",") if d.strip()]
    return meta, text


HEADING_RE = re.compile(r"^(#{1,4}\s+.+|(?:\d+(?:\.\d+)*\.?|Nhóm \d+\.|TÀI LIỆU \d+)\s+[A-ZÀ-Ỹ].{3,90})$")


def chunk_text(text: str, title: str, max_len: int = 900) -> list[dict]:
    """Chia theo tiêu đề; đoạn dài chia tiếp theo độ dài."""
    sections, cur_head, buf = [], title, []
    for line in text.splitlines():
        s = line.strip()
        if HEADING_RE.match(s) and len(s) < 110:
            if buf:
                sections.append((cur_head, "\n".join(buf)))
            cur_head, buf = s.lstrip("# ").strip(), []
        elif s:
            buf.append(s)
    if buf:
        sections.append((cur_head, "\n".join(buf)))
    out = []
    for head, body in sections:
        while body:
            if len(body) <= max_len:
                piece, body = body, ""
            else:
                cut = body.rfind("\n", 0, max_len)
                cut = cut if cut > max_len // 3 else max_len
                piece, body = body[:cut], body[cut:].lstrip()
            if len(piece) > 40:
                out.append({"heading": head, "text": piece})
    return out


def classify(text: str, prior: list[str] | None = None) -> list[str]:
    t = normalize_text(text)
    scores = {d: sum(t.count(k) for k in kws) for d, (_, kws) in DOMAINS.items()}
    picked = [d for d, s in sorted(scores.items(), key=lambda x: -x[1]) if s >= 2][:3]
    for d in prior or []:
        if d in DOMAINS and d not in picked:
            picked.append(d)
    return picked or ["general"]


def _scan() -> list[tuple[str, float]]:
    files = []
    for root, _, names in os.walk(KB_DIR):
        for n in names:
            if n.lower().endswith(EXTS) and not n.startswith((".", "~")):
                p = os.path.join(root, n)
                files.append((p, os.path.getmtime(p)))
    return sorted(files)


def _load_file(path: str) -> list[dict]:
    name = os.path.relpath(path, KB_DIR)
    if path.endswith(".jsonl"):
        out = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    if c.get("stages"):  # thư viện kịch bản (14_thu_vien_kich_ban.jsonl)
                        txt = (f"Kịch bản {c['id']}: {c['title']} ({c.get('category','')}). Diễn biến: {' '.join(c['stages'])} "
                               f"Câu thoại điển hình: {' | '.join(c.get('lines', []))} Điểm mấu chốt: {' '.join(c.get('key_points', []))} "
                               f"Cách xử lý: {' '.join(c.get('handling', []))} Nguồn: {'; '.join(c.get('sources', []))}")
                        out.append({"source": name, "title": "Thư viện kịch bản lừa đảo", "heading": f"{c['id']} – {c['title']}", "text": txt,
                                    "domains": classify(txt, c.get("domains"))})
                        continue
                    txt = (f"Tình huống {c.get('id','')}: {c.get('title','')}. {c.get('description','')} Dấu hiệu: "
                           f"{', '.join(c.get('indicators', []))}. Mức rủi ro: {c.get('risk','')}. Cách xử lý: {c.get('action','')}")
                    out.append({"source": name, "title": "Tình huống mẫu", "heading": c.get("title", ""), "text": txt,
                                "domains": classify(txt)})
        return out
    raw = read_file(path, path)
    meta, body = _frontmatter(raw) if path.endswith(".md") else ({}, raw)
    title = meta.get("title") or os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    chunks = chunk_text(body, title)
    for c in chunks:
        c.update(source=name, title=title, domains=classify(c["heading"] + "\n" + c["text"], meta.get("domains")))
    return chunks


def ensure_loaded(force: bool = False) -> dict:
    files = _scan()
    sig = tuple(files)
    with _lock:
        if not force and _state["sig"] == sig and _state["vec"] is not None:
            return _state
        chunks, errors = [], []
        for p, _ in files:
            try:
                chunks += _load_file(p)
            except Exception as e:  # file hỏng không làm sập cả kho
                errors.append(f"{os.path.relpath(p, KB_DIR)}: {e}")
        docs = [normalize_text(c["heading"] + " " + c["text"]) for c in chunks] or ["trong"]
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=1)
        mat = vec.fit_transform(docs)
        _state.update(sig=sig, chunks=chunks, vec=vec, mat=mat, loaded_at=time.strftime("%Y-%m-%d %H:%M:%S"), errors=errors)
        try:
            export_examples(chunks)
        except OSError:
            pass
        return _state


def search(query: str, domain: str | list[str] | None = None, k: int = 4, min_score: float = 0.08) -> list[dict]:
    st = ensure_loaded()
    if not st["chunks"] or not query.strip():
        return []
    q = st["vec"].transform([normalize_text(query)])
    sims = (st["mat"] @ q.T).toarray().ravel()
    doms = {domain} if isinstance(domain, str) else set(domain or [])
    order = np.argsort(-sims)
    out = []
    for i in order:
        if sims[i] < min_score or len(out) >= k:
            break
        c = st["chunks"][i]
        if doms and not (doms & set(c["domains"])):
            continue
        out.append({"title": c["title"], "heading": c["heading"], "source": c["source"], "text": c["text"],
                    "domains": [DOMAIN_LABELS.get(d, d) for d in c["domains"]], "score": round(float(sims[i]), 3)})
    return out


def brief(hits: list[dict], n: int = 2, length: int = 320) -> list[dict]:
    """Rút gọn kết quả để gắn vào kết quả của từng công cụ."""
    return [{"title": h["heading"] or h["title"], "source": h["source"],
             "text": (h["text"][:length] + "…") if len(h["text"]) > length else h["text"]} for h in hits[:n]]


# ---------------------------------------------------------------------------
# Trích tin nhắn / cuộc gọi mẫu làm dữ liệu huấn luyện bổ sung
# ---------------------------------------------------------------------------
QUOTE_RE = re.compile(r"[\"“]([^\"”\n]{30,400})[\"”]")


def extract_examples(chunks: list[dict]) -> list[dict]:
    seen, out = set(), []
    for c in chunks:
        if "mau" not in normalize_text(c["heading"] + " " + c["text"]):
            continue
        for m in QUOTE_RE.finditer(c["text"]):
            t = re.sub(r"\[\.\]", ".", m.group(1)).strip()
            # chỉ lấy câu hoàn chỉnh (viết hoa đầu câu), bỏ đoạn rời và câu trả lời mẫu của AI
            if t in seen or not t[0].isupper() or re.match(r"(?i)(rủi ro|đánh giá|mức|kết quả)\b", t) or not match_text_rules(t, TEXT_RULES):
                continue
            seen.add(t)
            kind = "call" if re.search(r"(?i)cuộc gọi|gọi điện|alo|mẹ ơi|con ơi", c["text"][:m.start()][-120:] + t) else "sms"
            out.append({"text": t, "label": 1, "kind": kind, "source": c["source"]})
    return out


def export_examples(chunks: list[dict]) -> int:
    ex = extract_examples(chunks)
    os.makedirs(os.path.dirname(EXAMPLES_PATH), exist_ok=True)
    with open(EXAMPLES_PATH, "w", encoding="utf-8") as f:
        for e in ex:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return len(ex)


def load_examples(kind: str) -> list[str]:
    ensure_loaded()
    if not os.path.exists(EXAMPLES_PATH):
        return []
    with open(EXAMPLES_PATH, encoding="utf-8") as f:
        return [e["text"] for e in map(json.loads, filter(str.strip, f)) if e["kind"] == kind]


# ---------------------------------------------------------------------------
# Thống kê + nạp tài liệu mới
# ---------------------------------------------------------------------------
def status() -> dict:
    st = ensure_loaded()
    by_file: dict[str, dict] = {}
    by_domain = {d: 0 for d in DOMAIN_LABELS}
    for c in st["chunks"]:
        f = by_file.setdefault(c["source"], {"file": c["source"], "title": c["title"], "chunks": 0, "domains": {}})
        f["chunks"] += 1
        for d in c["domains"]:
            by_domain[d] = by_domain.get(d, 0) + 1
            f["domains"][DOMAIN_LABELS.get(d, d)] = f["domains"].get(DOMAIN_LABELS.get(d, d), 0) + 1
    n_ex = 0
    if os.path.exists(EXAMPLES_PATH):
        with open(EXAMPLES_PATH, encoding="utf-8") as fh:
            n_ex = sum(1 for line in fh if line.strip())
    return {"files": list(by_file.values()), "total_chunks": len(st["chunks"]),
            "by_domain": {DOMAIN_LABELS[d]: n for d, n in by_domain.items()}, "examples": n_ex,
            "loaded_at": st["loaded_at"], "errors": st["errors"]}


def add_document(raw: bytes, filename: str) -> dict:
    name = re.sub(r"[^\w.\-]+", "_", os.path.basename(filename or "tai-lieu.txt"))[:120]
    if not name.lower().endswith(EXTS):
        raise ValueError("Chỉ nhận file .pdf, .docx, .md, .txt, .jsonl")
    text = read_file(raw, name)  # kiểm tra đọc được trước khi lưu
    if len(text.strip()) < 50:
        raise ValueError("Không đọc được chữ trong file (PDF dạng ảnh scan chưa hỗ trợ).")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
        f.write(raw)
    ensure_loaded(force=True)
    rel = os.path.relpath(os.path.join(UPLOAD_DIR, name), KB_DIR)
    info = next((f for f in status()["files"] if f["file"] == rel), {"chunks": 0, "domains": {}})
    ex = [e for e in extract_examples(_state["chunks"]) if e["source"] == rel]
    return {"file": rel, "chunks": info["chunks"], "domains": info["domains"], "examples": len(ex)}
