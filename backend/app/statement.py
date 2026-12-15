"""
Đọc bản sao kê / ảnh chụp giao dịch → danh sách giao dịch → tự tính đặc trưng từ lịch sử → chấm rủi ro.

Hỗ trợ:
- CSV, Excel (.xlsx, .xls): tự nhận cột Ngày / Ghi nợ / Ghi có / Số tiền / Nội dung / Người nhận
  theo tên cột thường gặp trong sao kê các ngân hàng Việt Nam (có dấu, không dấu, tiếng Anh).
- PDF sao kê (dạng văn bản, không phải ảnh scan): đọc bảng, nếu không có bảng thì đọc từng dòng.
- Ảnh chụp màn hình (PNG/JPG): đọc bằng Groq vision (nếu có GROQ_API_KEY), nếu không thì OCR chạy trên
  máy bằng EasyOCR (cài từ requirements-ai.txt).

Đặc trưng tự suy ra từ lịch sử: mức chi trung bình, giờ giao dịch, người nhận mới, số giao dịch trong 24h,
nội dung chuyển khoản. Đặc trưng không có trong sao kê (thiết bị mới, đang nghe điện thoại, tuổi tài khoản nhận)
người dùng có thể khai thêm cho giao dịch gần nhất.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta
from statistics import median

import pandas as pd

from . import net
from .analyzers import TX_ADVICE, score_transactions
from .features import normalize_text

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_TX = 1000


class StatementError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Chuẩn hóa số tiền, ngày giờ
# ---------------------------------------------------------------------------
AMOUNT_RE = re.compile(r"[-+−]?\(?\d{1,3}(?:[.,\s]\d{3})+(?:[.,]\d{1,2})?\)?|[-+−]?\d{4,}(?:[.,]\d{1,2})?")


def parse_amount(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("−", "-").replace(" ", " ")
    s = re.sub(r"(?i)\s*(vnd|vnđ|đ|d)\s*$", "", s).strip()
    if not s or s in ("-", "--"):
        return None
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("+-() ").replace(" ", "")
    if not re.fullmatch(r"[\d.,]+", s):
        return None
    if "." in s and "," in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        ip, _, fp = s.rpartition(dec)
        s = re.sub(r"[.,]", "", ip) + ("." + fp if fp else "")
    elif "." in s or ",":
        sep = "." if "." in s else ","
        parts = s.split(sep) if sep in s else [s]
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            s = "".join(parts)  # dấu phân cách hàng nghìn
        elif len(parts) == 2:
            s = parts[0] + "." + parts[1]
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


DATE_PATTERNS = [
    (re.compile(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})(?:[ T,]+(\d{1,2})[:h](\d{2})(?::(\d{2}))?)?"), "dmy"),
    (re.compile(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})(?:[ T,]+(\d{1,2})[:h](\d{2})(?::(\d{2}))?)?"), "ymd"),
]
TIME_FIRST = re.compile(r"(\d{1,2})[:h](\d{2})(?::(\d{2}))?\s*[-,]?\s*(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})")


def parse_datetime(v) -> tuple[datetime | None, bool]:
    """Trả về (thời điểm, có_giờ_hay_không)."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None, False
    if isinstance(v, (pd.Timestamp, datetime)):
        d = pd.Timestamp(v).to_pydatetime()
        return d, bool(d.hour or d.minute)
    s = str(v)
    m = TIME_FIRST.search(s)
    if m:
        hh, mi, ss, d, mo, y = m.groups()
        try:
            return datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss or 0)), True
        except ValueError:
            pass
    for rx, order in DATE_PATTERNS:
        m = rx.search(s)
        if m:
            a, b, c, hh, mi, ss = m.groups()
            y, mo, d = (int(c), int(b), int(a)) if order == "dmy" else (int(a), int(b), int(c))
            try:
                return datetime(y, mo, d, int(hh or 0), int(mi or 0), int(ss or 0)), hh is not None
            except ValueError:
                continue
    return None, False


# ---------------------------------------------------------------------------
# Nhận diện cột của bảng sao kê
# ---------------------------------------------------------------------------
def _col_role(name: str) -> str | None:
    n = normalize_text(str(name)).strip()
    n = re.sub(r"\s+", " ", n)
    if not n or n.startswith("unnamed"):
        return None
    if "so du" in n or "balance" in n:
        return "balance"
    if any(k in n for k in ("ghi no", "debit", "tien ra", "so tien chi", "chi ra", "withdraw", "rut ra")) or n in ("no", "chi", "ps no"):
        return "debit"
    if any(k in n for k in ("ghi co", "credit", "tien vao", "so tien thu", "deposit")) or n in ("co", "thu", "ps co"):
        return "credit"
    if any(k in n for k in ("ngay", "date", "thoi gian", "time")):
        return "date"
    if any(k in n for k in ("gio", "hour")):
        return "time"
    if any(k in n for k in ("so tien", "amount", "phat sinh", "gia tri")):
        return "amount"
    if any(k in n for k in ("nguoi nhan", "nguoi huong", "doi ung", "beneficiary", "counterparty", "ten tk", "den tai khoan")):
        return "counterparty"
    if any(k in n for k in ("noi dung", "dien giai", "mo ta", "description", "chi tiet", "remark", "narrative", "details")):
        return "description"
    if any(k in n for k in ("loai", "type", "thu/chi", "chieu")):
        return "type"
    return None


def _find_header(df: pd.DataFrame) -> pd.DataFrame:
    """Sao kê thường có vài dòng tiêu đề ngân hàng phía trên – tìm dòng nào là dòng tên cột."""
    def score(cells):
        roles = {_col_role(c) for c in cells}
        return len(roles & {"date", "debit", "credit", "amount", "description"})
    if score(df.columns) >= 2:
        return df
    for i in range(min(40, len(df))):
        cells = [str(x) for x in df.iloc[i].tolist()]
        if score(cells) >= 2:
            new = df.iloc[i + 1:].copy()
            new.columns = [c if c and c != "nan" else f"col{j}" for j, c in enumerate(cells)]
            return new
    raise StatementError("Không tìm thấy dòng tiêu đề (Ngày, Số tiền, Nội dung...) trong bảng sao kê.")


def table_to_transactions(df: pd.DataFrame) -> list[dict]:
    df = _find_header(df.dropna(how="all"))
    roles: dict[str, str] = {}
    for c in df.columns:
        r = _col_role(c)
        if r and r not in roles:
            roles[r] = c
    if "date" not in roles or not ({"debit", "credit", "amount"} & roles.keys()):
        raise StatementError("Bảng sao kê thiếu cột ngày giao dịch hoặc cột số tiền.")
    txs = []
    for _, row in df.iterrows():
        when, has_time = parse_datetime(row[roles["date"]])
        if when is None:
            continue
        if "time" in roles and not has_time:
            t, ok = parse_datetime(f"{when:%d/%m/%Y} {row[roles['time']]}")
            if ok:
                when, has_time = t, True
        amount, direction = None, None
        d = parse_amount(row[roles["debit"]]) if "debit" in roles else None
        c = parse_amount(row[roles["credit"]]) if "credit" in roles else None
        if d:
            amount, direction = abs(d), "out"
        elif c:
            amount, direction = abs(c), "in"
        elif "amount" in roles:
            a = parse_amount(row[roles["amount"]])
            if a:
                amount = abs(a)
                direction = "out" if a < 0 else "in"
                if "type" in roles:
                    t = normalize_text(str(row[roles["type"]]))
                    if any(k in t for k in ("chi", "no", "debit", "out", "-")):
                        direction = "out"
                    elif any(k in t for k in ("thu", "co", "credit", "in", "+")):
                        direction = "in"
        if not amount:
            continue
        desc = str(row[roles["description"]]) if "description" in roles else ""
        cp = str(row[roles["counterparty"]]) if "counterparty" in roles else ""
        txs.append({"time": when, "has_time": has_time, "amount": amount, "direction": direction,
                    "description": "" if desc == "nan" else desc.strip(), "counterparty": "" if cp == "nan" else cp.strip()})
    return txs


def text_to_transactions(text: str) -> list[dict]:
    """Đọc sao kê dạng văn bản (PDF không có bảng, kết quả OCR): mỗi dòng có ngày + số tiền là một giao dịch."""
    txs = []
    for line in text.splitlines():
        when, has_time = parse_datetime(line)
        if not when:
            continue
        rest = line
        for rx, _ in DATE_PATTERNS:
            rest = rx.sub(" ", rest)
        rest = TIME_FIRST.sub(" ", rest)
        amts = [(m.group(0), parse_amount(m.group(0))) for m in AMOUNT_RE.finditer(rest)]
        amts = [(raw, a) for raw, a in amts if a and abs(a) >= 1000]
        if not amts:
            continue
        raw, a = amts[0]
        direction = "in" if raw.strip().startswith("+") else "out"
        desc = AMOUNT_RE.sub(" ", rest)
        desc = re.sub(r"\s+", " ", desc).strip(" |-")
        txs.append({"time": when, "has_time": has_time, "amount": abs(a), "direction": direction,
                    "description": desc[:200], "counterparty": ""})
    return txs


# ---------------------------------------------------------------------------
# Đọc file
# ---------------------------------------------------------------------------
def read_csv(raw: bytes) -> list[dict]:
    for enc in ("utf-8-sig", "utf-16", "cp1258", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    import csv
    sep = ";" if text.count(";") > text.count(",") else ("\t" if text.count("\t") > text.count(",") else ",")
    rows = list(csv.reader(io.StringIO(text), delimiter=sep))
    width = max((len(r) for r in rows), default=0)
    df = pd.DataFrame([r + [""] * (width - len(r)) for r in rows]).replace("", None)
    return table_to_transactions(df)


def read_excel(raw: bytes) -> list[dict]:
    sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None)
    errors = []
    for df in sheets.values():
        try:
            txs = table_to_transactions(df)
            if txs:
                return txs
        except StatementError as e:
            errors.append(str(e))
    raise StatementError(errors[0] if errors else "File Excel không có giao dịch nào.")


def read_pdf(raw: bytes) -> list[dict]:
    import pdfplumber
    tables, text = [], []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages[:50]:
            for t in page.extract_tables():
                tables.append(t)
            text.append(page.extract_text() or "")
    if tables:
        # gộp các bảng cùng số cột (bảng sao kê thường kéo dài nhiều trang)
        width = max(len(t[0]) for t in tables if t)
        rows = [r for t in tables if t and len(t[0]) == width for r in t]
        try:
            txs = table_to_transactions(pd.DataFrame(rows))
            if txs:
                return txs
        except StatementError:
            pass
    full = "\n".join(text)
    if len(full.strip()) < 20:
        raise StatementError("PDF là ảnh scan (không có chữ). Hãy chụp màn hình và tải lên dạng ảnh, hoặc xuất sao kê Excel.")
    txs = text_to_transactions(full)
    if not txs:
        raise StatementError("Không đọc được giao dịch nào trong file PDF.")
    return txs


VISION_PROMPT = """Đây là ảnh chụp màn hình giao dịch ngân hàng hoặc sao kê tài khoản tại Việt Nam.
Hãy trích xuất TẤT CẢ giao dịch nhìn thấy, trả về JSON đúng dạng:
{"transactions":[{"time":"dd/mm/yyyy HH:MM","amount":1500000,"direction":"out","counterparty":"tên hoặc số tài khoản người nhận/người chuyển","description":"nội dung chuyển khoản"}],
 "is_receipt": true,
 "amount_in_words": "số tiền viết bằng chữ nếu có trên ảnh, nguyên văn, nếu không có thì để rỗng",
 "transaction_id": "mã giao dịch / mã tham chiếu nguyên văn, nếu không có thì để rỗng",
 "status": "trạng thái giao dịch nguyên văn (ví dụ: Thành công, Đang xử lý)",
 "visual_anomalies": ["chỉ liệt kê bất thường NHÌN THẤY RÕ cho thấy ảnh bị chỉnh sửa: font chữ/cỡ chữ/độ đậm của số tiền hoặc tên khác phần còn lại, chữ không thẳng hàng, nền xung quanh một vùng chữ bị lệch màu, nhòe hoặc răng cưa cục bộ. Nếu không có thì để mảng rỗng"],
 "bank_name": "tên ngân hàng / ứng dụng hiển thị trên ảnh",
 "text_issues": ["chữ/số bị méo, nhòe, ký tự vô nghĩa, chữ cái biến dạng (dấu hiệu ảnh tạo bằng AI). Nội dung chuyển khoản viết KHÔNG DẤU hoặc IN HOA là BÌNH THƯỜNG, không ghi vào đây. Rỗng nếu không thấy"],
 "layout_issues": ["các mục không thẳng hàng, khoảng cách không đều, cỡ chữ không thống nhất. Rỗng nếu không thấy"],
 "logo_issues": ["logo/biểu tượng ngân hàng sai thiết kế, méo, sai màu. Rỗng nếu không thấy"],
 "amount_consistent": "true nếu số tiền ở mọi vị trí trên ảnh giống nhau, false nếu khác nhau, null nếu chỉ có một vị trí"}
Quy tắc: amount là số nguyên VND không dấu phân cách; direction là "out" nếu tiền chuyển đi/trừ tiền (-), "in" nếu nhận tiền (+);
is_receipt = true nếu ảnh là màn hình/biên lai của MỘT giao dịch chuyển tiền; nếu không thấy giờ thì ghi "dd/mm/yyyy";
không bịa thông tin không có trong ảnh. Chỉ trả về JSON."""


def _groq_vision(raw: bytes, mime: str) -> tuple[list[dict], dict]:
    payload = {
        "model": GROQ_VISION_MODEL,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": VISION_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}},
        ]}],
    }
    req = urllib.request.Request(GROQ_CHAT_URL, data=json.dumps(payload).encode(), method="POST", headers={
        "Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "safe-bank-ai/1.0"})
    net.groq_take()
    with urllib.request.urlopen(req, timeout=90) as r:
        content = json.loads(r.read())["choices"][0]["message"]["content"]
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    m = re.search(r"\{.*\}", content, re.S)
    data = json.loads(m.group(0) if m else content)
    txs = []
    for t in data.get("transactions", []):
        when, has_time = parse_datetime(t.get("time"))
        amount = parse_amount(t.get("amount"))
        if not when or not amount:
            continue
        txs.append({"time": when, "has_time": has_time, "amount": abs(amount),
                    "direction": "in" if str(t.get("direction", "out")).lower().startswith("in") else "out",
                    "counterparty": str(t.get("counterparty") or ""), "description": str(t.get("description") or "")})
    info = {k: data.get(k) for k in ("amount_in_words", "transaction_id", "status", "visual_anomalies", "is_receipt", "bank_name",
                                     "text_issues", "layout_issues", "logo_issues", "amount_consistent")}
    if info.get("is_receipt") is None:
        info["is_receipt"] = len(txs) == 1
    return txs, info


_ocr = None


def _local_ocr(raw: bytes) -> str:
    global _ocr
    try:
        import easyocr
    except ImportError as e:
        raise StatementError("Đọc ảnh cần GROQ_API_KEY (khuyên dùng) hoặc cài OCR trên máy: pip install -r requirements-ai.txt") from e
    if _ocr is None:
        print("Đang nạp OCR tiếng Việt (lần đầu sẽ tải mô hình)...")
        _ocr = easyocr.Reader(["vi", "en"], gpu=False)
    lines = _ocr.readtext(raw, detail=1, paragraph=False)
    # ghép các ô chữ cùng hàng (theo tọa độ y) thành một dòng
    items = sorted(((min(p[1] for p in box), min(p[0] for p in box), txt) for box, txt, _ in lines))
    rows, cur, last_y = [], [], None
    for y, x, txt in items:
        if last_y is not None and abs(y - last_y) > 14:
            rows.append(" ".join(t for _, t in sorted(cur)))
            cur = []
        cur.append((x, txt))
        last_y = y
    if cur:
        rows.append(" ".join(t for _, t in sorted(cur)))
    return "\n".join(rows)


def screenshot_from_text(text: str) -> list[dict]:
    """Ảnh chụp 1 giao dịch chuyển khoản thành công: tìm số tiền, thời gian, người nhận, nội dung."""
    when, has_time = parse_datetime(text)
    amts = []
    for m in AMOUNT_RE.finditer(text):
        tail = text[m.end():m.end() + 6].lower()
        a = parse_amount(m.group(0))
        if a and abs(a) >= 1000 and (("vnd" in tail) or ("đ" in tail) or m.group(0).strip().startswith(("-", "+"))):
            amts.append(abs(a))
    if not amts:
        amts = [abs(a) for a in (parse_amount(m.group(0)) for m in AMOUNT_RE.finditer(text)) if a and 10_000 <= abs(a) < 10**11]
    if not amts:
        return []
    norm = text.splitlines()

    def after(keys):
        for i, line in enumerate(norm):
            n = normalize_text(line)
            for k in keys:
                if k in n:
                    rest = line[n.index(k) + len(k):].strip(" :")
                    return rest or (norm[i + 1].strip() if i + 1 < len(norm) else "")
        return ""
    return [{"time": when or datetime.now(), "has_time": has_time, "amount": max(amts), "direction": "out",
             "counterparty": after(["nguoi nhan", "ten nguoi huong", "nguoi huong", "den tai khoan", "tai khoan nhan", "chuyen den"]),
             "description": after(["noi dung", "loi nhan", "dien giai"])}]


TID_RE = re.compile(r"(?:ma giao dich|ma gd|ma tham chieu|so tham chieu|ma ft|transaction id|ref)[\s:#.]*([a-z0-9][a-z0-9\-]{4,30})")


def read_image(raw: bytes, mime: str) -> tuple[list[dict], str, dict]:
    if GROQ_API_KEY:
        try:
            txs, info = _groq_vision(raw, mime)
            if txs:
                return txs, f"Groq vision ({GROQ_VISION_MODEL})", info
        except Exception as e:
            print("Groq vision lỗi:", e, "→ thử OCR trên máy")
    text = _local_ocr(raw)
    txs = text_to_transactions(text)
    if len(txs) <= 1:
        txs = screenshot_from_text(text) or txs
    if not txs:
        raise StatementError("Không đọc được giao dịch trong ảnh. Hãy chụp rõ màn hình có số tiền và thời gian.")
    return txs, "OCR trên máy (EasyOCR)", ocr_info(text, len(txs))


def ocr_info(text: str, n_tx: int) -> dict:
    """Lấy mã giao dịch, trạng thái từ văn bản OCR để kiểm tra bill."""
    norm = normalize_text(text)
    m = TID_RE.search(norm)
    tid = ""
    if m:  # lấy lại nguyên văn (giữ chữ hoa) từ văn bản gốc
        idx = norm.find(m.group(1))
        tid = text[idx: idx + len(m.group(1))] if idx >= 0 else m.group(1)
    status = next((k for k in ("thanh cong", "dang xu ly", "that bai", "cho xu ly") if k in norm), "")
    return {"text": text, "transaction_id": tid, "status": status, "visual_anomalies": [], "is_receipt": n_tx == 1}


# ---------------------------------------------------------------------------
# Suy ra đặc trưng từ lịch sử + chấm điểm
# ---------------------------------------------------------------------------
ACC_RE = re.compile(r"\b\d{8,19}\b")
NAME_RE = re.compile(r"(?:den|toi|cho|nhan|ck|chuyen tien)\s+([a-z]+(?:\s+[a-z]+){1,4})")


def recipient_key(tx: dict) -> str | None:
    src = f"{tx.get('counterparty', '')} {tx.get('description', '')}"
    m = ACC_RE.search(src)
    if m:
        return m.group(0)
    cp = normalize_text(tx.get("counterparty") or "").strip()
    if len(cp) >= 3:
        return re.sub(r"\s+", " ", cp)
    m = NAME_RE.search(normalize_text(tx.get("description") or ""))
    return m.group(1) if m else None


def evaluate(txs: list[dict], extra: dict | None = None) -> dict:
    extra = extra or {}
    warnings = []
    if not txs:
        raise StatementError("Không tìm thấy giao dịch nào.")
    if len(txs) > MAX_TX:
        warnings.append(f"Sao kê có {len(txs)} giao dịch, chỉ phân tích {MAX_TX} giao dịch gần nhất.")
    txs = sorted(txs, key=lambda t: t["time"])[-MAX_TX:]
    outs = [t for t in txs if t["direction"] == "out"]
    if not outs:
        raise StatementError("Không có giao dịch chuyển tiền đi (ghi nợ) nào để đánh giá.")

    all_out_median = median(t["amount"] for t in outs)
    user_avg = extra.get("avg_amount")
    if len(outs) < 3 and not user_avg:
        warnings.append("Có ít giao dịch nên chưa biết mức chi tiêu thường ngày. Hãy nhập 'Mức chuyển trung bình' để đánh giá chính xác hơn.")
    if not any(t["has_time"] for t in outs):
        warnings.append("Sao kê không có giờ giao dịch, tạm coi là 12h trưa.")

    seen: set[str] = set()
    prev_out: list[dict] = []
    features = []
    for t in txs:
        key = recipient_key(t)
        if t["direction"] == "out":
            hist = [p["amount"] for p in prev_out]
            avg = user_avg or (median(hist) if len(hist) >= 3 else all_out_median)
            new_rec = bool(key) and key not in seen and len(prev_out) >= 3
            last24 = sum(1 for p in prev_out if timedelta(0) <= t["time"] - p["time"] <= timedelta(hours=24))
            features.append({"amount": t["amount"], "avg_amount": avg, "hour": t["time"].hour if t["has_time"] else 12,
                             "new_recipient": new_rec, "recipient_age_days": 365, "tx_last_24h": last24,
                             "note": f"{t['description']} {t['counterparty']}"})
            prev_out.append(t)
        if key:
            seen.add(key)

    # thông tin người dùng khai thêm → áp dụng cho giao dịch chuyển đi gần nhất
    last = features[-1]
    for k in ("new_device", "on_call", "location_change"):
        if extra.get(k):
            last[k] = True
    if extra.get("recipient_age_days") is not None:
        last["recipient_age_days"] = int(extra["recipient_age_days"])
    if extra.get("new_recipient"):
        last["new_recipient"] = True

    scores = score_transactions(features)
    result_rows = []
    oi = 0
    for t in txs:
        row = {"time": t["time"].strftime("%d/%m/%Y %H:%M") if t["has_time"] else t["time"].strftime("%d/%m/%Y"),
               "amount": t["amount"], "direction": t["direction"], "counterparty": t["counterparty"][:80],
               "description": t["description"][:160]}
        if t["direction"] == "out":
            row.update(scores[oi])
            row["features"] = {k: v for k, v in features[oi].items() if k != "note"}
            oi += 1
        result_rows.append(row)

    out_rows = [r for r in result_rows if r["direction"] == "out"]
    counts = {c: sum(1 for r in out_rows if r["level_code"] == c) for c in ("low", "medium", "high")}
    worst = max(out_rows, key=lambda r: r["score"])
    return {
        "module": "statement_check",
        "summary": {"total": len(result_rows), "outgoing": len(out_rows), "incoming": len(result_rows) - len(out_rows),
                    "by_level": counts, "total_out": sum(r["amount"] for r in out_rows),
                    "period": f"{txs[0]['time']:%d/%m/%Y} – {txs[-1]['time']:%d/%m/%Y}"},
        "worst": {"time": worst["time"], "amount": worst["amount"], "score": worst["score"], "level": worst["level"],
                  "level_code": worst["level_code"]},
        "advice": TX_ADVICE[worst["level_code"]],
        "transactions": result_rows[::-1],  # mới nhất lên đầu
        "warnings": warnings,
    }


def analyze_statement(raw: bytes, filename: str, content_type: str, extra: dict | None = None) -> dict:
    ext = os.path.splitext(filename.lower())[1]
    source, info = "", None
    try:
        if ext in (".csv", ".txt"):
            txs, source = read_csv(raw), "CSV"
        elif ext in (".xlsx", ".xls", ".xlsm"):
            txs, source = read_excel(raw), "Excel"
        elif ext == ".pdf" or content_type == "application/pdf":
            txs, source = read_pdf(raw), "PDF"
        elif ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp") or content_type.startswith("image/"):
            mime = content_type if content_type.startswith("image/") else "image/png"
            txs, source, info = read_image(raw, mime)
        else:
            raise StatementError("Định dạng chưa hỗ trợ. Hãy dùng CSV, Excel, PDF hoặc ảnh chụp màn hình (PNG/JPG).")
    except StatementError:
        raise
    except Exception as e:
        raise StatementError(f"Không đọc được file ({type(e).__name__}). Kiểm tra lại file sao kê.") from e
    res = evaluate(txs, extra)
    res["source"] = source
    if info is not None:
        from .bill_check import check_bill
        main_tx = max(txs, key=lambda t: t["amount"])
        res["bill_check"] = check_bill(raw, main_tx, info)
    return res


def image_to_text(raw: bytes, mime: str = "image/png") -> tuple[str, str]:
    """Chép lại chữ trong ảnh chụp màn hình (trang MXH, tin nhắn). Trả (văn bản, nguồn đọc)."""
    if GROQ_API_KEY:
        payload = {"model": GROQ_VISION_MODEL, "temperature": 0, "max_tokens": 1500, "messages": [{"role": "user", "content": [
            {"type": "text", "text": "Chép lại NGUYÊN VĂN toàn bộ chữ nhìn thấy trong ảnh (tên trang, bài đăng, bình luận, tin nhắn, số điện thoại, số tài khoản, đường link), mỗi khối một dòng. Không bình luận, không thêm chữ không có trong ảnh."},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}}]}]}
        req = urllib.request.Request(GROQ_CHAT_URL, data=json.dumps(payload).encode(), method="POST", headers={
            "Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "safe-bank-ai/1.0"})
        try:
            net.groq_take()
            with urllib.request.urlopen(req, timeout=60) as r:
                content = json.loads(r.read())["choices"][0]["message"]["content"] or ""
            return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip(), f"Groq {GROQ_VISION_MODEL}"
        except Exception:  # noqa: BLE001
            pass
    return _local_ocr(raw), "EasyOCR (trên máy)"
