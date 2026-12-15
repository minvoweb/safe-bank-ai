"""SAFE BANK AI – API backend (FastAPI)."""
from __future__ import annotations

import json
import re
import os

# Máy chủ miễn phí chỉ có một phần nhỏ CPU: thư viện tính toán (OpenBLAS/OpenMP) tự mở nhiều luồng
# sẽ tranh nhau CPU và chậm đi hàng chục lần → giới hạn 1–2 luồng (đặt trước khi import numpy).
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, os.environ.get("CPU_THREADS", "1"))
import threading
import time
from contextlib import asynccontextmanager

import tempfile

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import chat as chatbot
from . import db, image_check, intent, knowledge, lookup, net, reports, reputation, risk_engine, social_trust, speech, statement
from .analyzers import analyze_call, analyze_message, analyze_transaction, models
from .train import MODEL_DIR

@asynccontextmanager
async def lifespan(_app):
    models()  # nạp (hoặc huấn luyện lần đầu) mô hình khi khởi động
    if not speech.GROQ_API_KEY:
        speech.preload_in_background()  # nạp sẵn mô hình giọng nói để lần đầu không phải chờ
    image_check.preload_in_background()  # nạp sẵn mô hình phát hiện ảnh AI (nếu đã cài)
    from . import ai_detector
    threading.Thread(target=ai_detector.load, daemon=True).start()  # mô hình Community Forensics (tự tải ~87MB lần đầu)
    reputation.prefetch()  # tải danh sách phishing ở nền
    threading.Thread(target=_warm, daemon=True).start()  # làm nóng Knowledge Base + bộ phân tích
    yield


def _warm():
    """Chạy thử một lần ở nền để yêu cầu đầu tiên của người dùng không phải chịu thời gian khởi tạo."""
    t = time.perf_counter()
    try:
        knowledge.search("otp ngân hàng", "message")
        analyze_message("Tài khoản bị khóa, vui lòng xác thực OTP")
        intent.rule_intent("chuyển tiền gấp")
    except Exception as e:  # noqa: BLE001
        print("Làm nóng lỗi:", e)
    WARM["ms"] = round((time.perf_counter() - t) * 1000)
    WARM["ready"] = True


WARM = {"ready": False, "ms": None, "started": time.time()}


app = FastAPI(title="SAFE BANK AI API", version="1.0.0", lifespan=lifespan,
              description="API phân tích rủi ro lừa đảo – bản demo cuộc thi (dữ liệu giả lập).")

# CORS: mặc định chỉ cho trang web chính thức + máy cá nhân. Đặt ALLOWED_ORIGINS="*" nếu muốn mở cho mọi nguồn.
DEFAULT_ORIGINS = "https://safe-bank-ai-six.vercel.app,http://localhost:3000,http://127.0.0.1:3000"
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"],
                   allow_origin_regex=r"https://safe-bank-ai[a-z0-9-]*\.vercel\.app",
                   expose_headers=["X-Process-Time-Ms"])

# Giới hạn lượt gọi theo IP (trong bộ nhớ): chặn gọi dồn làm hết hạn mức AI. Đặt RATE_LIMIT_OFF=1 để tắt.
HEAVY_PATHS = ("/api/chat", "/api/ocr", "/api/image-check", "/api/bill-check", "/api/statement-check",
               "/api/trust-check/audio", "/api/check/social-image", "/api/admin/")
HEAVY_LIMIT = int(os.getenv("RATE_LIMIT_HEAVY", "20"))      # lượt / 10 phút / IP cho công cụ dùng AI đọc ảnh, giọng nói, chat
GENERAL_LIMIT = int(os.getenv("RATE_LIMIT_GENERAL", "120"))  # lượt / 10 phút / IP cho mọi yêu cầu POST khác
RATE_WINDOW = 600
_hits: dict[tuple[str, str], list[float]] = {}
_hits_lock = threading.Lock()


def _client_ip(request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else "") or (request.client.host if request.client else "?")


def rate_check(ip: str, bucket: str, limit: int, now: float | None = None) -> bool:
    """True nếu còn lượt. Cửa sổ trượt RATE_WINDOW giây."""
    now = time.time() if now is None else now
    with _hits_lock:
        q = _hits.setdefault((ip, bucket), [])
        while q and now - q[0] > RATE_WINDOW:
            q.pop(0)
        if len(q) >= limit:
            return False
        q.append(now)
        if len(_hits) > 20000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > RATE_WINDOW][:5000]:
                _hits.pop(k, None)
        return True


@app.middleware("http")
async def rate_limit(request, call_next):
    if request.method == "POST" and request.url.path.startswith("/api/") and os.getenv("RATE_LIMIT_OFF") != "1":
        ip = _client_ip(request)
        heavy = request.url.path.startswith(HEAVY_PATHS)
        ok = rate_check(ip, "heavy", HEAVY_LIMIT) if heavy else rate_check(ip, "general", GENERAL_LIMIT)
        if not ok:
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "Bạn đang kiểm tra quá nhanh. Vui lòng thử lại sau vài phút."}, status_code=429)
    return await call_next(request)


@app.middleware("http")
async def timing(request, call_next):
    """Đo thời gian xử lý mỗi yêu cầu (header X-Process-Time-Ms) và ghi log yêu cầu chậm."""
    t = time.perf_counter()
    resp = await call_next(request)
    ms = round((time.perf_counter() - t) * 1000)
    resp.headers["X-Process-Time-Ms"] = str(ms)
    if ms > 3000:
        print(f"Chậm: {request.method} {request.url.path} {ms} ms")
    return resp


class MessageIn(BaseModel):
    text: str = Field("", max_length=5000, description="Nội dung tin nhắn")
    url: str | None = Field(None, max_length=2000, description="Đường link cần kiểm tra (tùy chọn)")


class CallIn(BaseModel):
    transcript: str = Field(..., min_length=3, max_length=8000, description="Nội dung cuộc gọi")
    caller: str | None = Field(None, max_length=30, description="Số điện thoại gọi đến (tùy chọn)")


class TransactionIn(BaseModel):
    amount: float = Field(..., gt=0, description="Số tiền giao dịch (VND)")
    avg_amount: float = Field(..., gt=0, description="Số tiền giao dịch trung bình thường ngày (VND)")
    hour: int = Field(..., ge=0, le=23)
    new_recipient: bool = False
    recipient_age_days: int = Field(365, ge=0, le=20000)
    tx_last_24h: int = Field(0, ge=0, le=500)
    new_device: bool = False
    location_change: bool = False
    on_call: bool = False
    note: str = Field("", max_length=300)


@app.get("/")
def root():
    return {"name": "SAFE BANK AI API", "docs": "/docs", "status": "ok"}


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "supabase" if db.enabled() else "memory",
            "speech": speech.available(), "speech_engine": speech.engine_name(),
            "image_model": image_check.model_name() if (image_check.ai_detector_ready() or image_check.model_installed()) else None,
            "statement_image_reader": "groq" if statement.GROQ_API_KEY else "local-ocr",
            "warm": WARM["ready"], "warm_ms": WARM["ms"], "ai_quota": net.groq_usage(), "uptime_s": round(time.time() - WARM["started"])}


def with_kb(r: dict, domain, query: str = "") -> dict:
    """Gắn 1–2 đoạn kiến thức liên quan (Knowledge Base) theo đúng mảng của công cụ."""
    q = " ".join([query[:600]] + [x.get("message", "") for x in r.get("signals", [])][:4] + r.get("scenarios", [])[:2])
    try:
        r["knowledge"] = knowledge.brief(knowledge.search(q, domain, k=2))
    except Exception as e:  # Knowledge Base lỗi không làm hỏng kết quả kiểm tra
        print("Knowledge Base lỗi:", e)
        r["knowledge"] = []
    return r


@app.post("/api/scam-check")
def scam_check(body: MessageIn):
    if not body.text.strip() and not (body.url or "").strip():
        raise HTTPException(400, "Vui lòng nhập tin nhắn hoặc đường link.")
    if not body.text.strip():  # chỉ có đường link → kiểm tra như một website (bảng D)
        r = lookup.check_website(body.url or "")
        r["module"] = "scam_checker"
    else:
        r = analyze_message(body.text, body.url, use_llm=True)
    db.log_scan("scam_checker", r["level_code"], r["score"], body.text or body.url or "")
    return with_kb(r, ["message", "link"], body.text or body.url or "")


@app.post("/api/trust-check")
def trust_check(body: CallIn):
    r = analyze_call(body.transcript, body.caller, use_llm=True)
    db.log_scan("trust_check", r["level_code"], r["score"], body.transcript)
    return with_kb(r, ["call", "phone"], body.transcript)


MAX_UPLOAD_MB = 25
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".webm", ".aac", ".mp4", ".flac", ".amr", ".3gp", ".wma"}


@app.post("/api/trust-check/audio")
def trust_check_audio(file: UploadFile = File(...), caller: str | None = Form(None)):
    """Tải file ghi âm cuộc gọi → chuyển thành văn bản (Whisper) → phân tích như Trust Check."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in AUDIO_EXT and not (file.content_type or "").startswith(("audio/", "video/")):
        raise HTTPException(400, "Vui lòng chọn file ghi âm (mp3, m4a, wav, ogg, webm, aac...).")
    data = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File quá lớn (tối đa {MAX_UPLOAD_MB}MB).")
    if not data:
        raise HTTPException(400, "File ghi âm rỗng.")
    with tempfile.NamedTemporaryFile(suffix=ext or ".audio", delete=False) as tmp:
        tmp.write(data)
        path = tmp.name
    try:
        stt = speech.transcribe(path)
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(400, f"Không đọc được file ghi âm này. Hãy thử định dạng mp3/m4a/wav. ({type(e).__name__})")
    finally:
        os.unlink(path)
    if len(stt["text"]) < 3:
        raise HTTPException(422, "Không nghe được lời nói trong file ghi âm (file im lặng hoặc quá nhiễu).")
    r = analyze_call(stt["text"], caller, use_llm=True)
    db.log_scan("trust_check", r["level_code"], r["score"], "[ghi âm] " + stt["text"])
    r = {**r, "transcript": stt["text"], "segments": stt["segments"], "audio_duration": stt["duration"],
         "transcribe_seconds": stt["seconds"], "whisper_model": stt["model"]}
    return with_kb(r, ["call", "phone"], r.get("transcript", ""))


def _read_upload(file: UploadFile, max_mb: int) -> bytes:
    data = file.file.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(413, f"File quá lớn (tối đa {max_mb}MB).")
    if not data:
        raise HTTPException(400, "File rỗng.")
    return data


@app.post("/api/image-check")
def image_check_api(file: UploadFile = File(...)):
    """Kiểm tra ảnh có dấu hiệu do AI tạo ra / chỉnh sửa (Deepfake)."""
    data = _read_upload(file, 15)
    try:
        r = image_check.analyze_image(data)
    except Exception as e:
        if "cannot identify image" in str(e).lower():
            raise HTTPException(400, "Không đọc được ảnh. Hãy dùng ảnh JPG, PNG hoặc WEBP (ảnh HEIC của iPhone cần đổi sang JPG).")
        raise
    db.log_scan("image_check", r["level_code"], r["score"], f"[ảnh] {file.filename}")
    return with_kb(r, "image", "ảnh AI deepfake chỉnh sửa")


@app.post("/api/statement-check")
def statement_check(
    file: UploadFile = File(...),
    avg_amount: float | None = Form(None),
    recipient_age_days: int | None = Form(None),
    new_recipient: bool = Form(False),
    new_device: bool = Form(False),
    on_call: bool = Form(False),
    location_change: bool = Form(False),
):
    """Tải sao kê (CSV/Excel/PDF) hoặc ảnh chụp giao dịch → chấm rủi ro từng giao dịch chuyển đi."""
    data = _read_upload(file, 20)
    extra = {"avg_amount": avg_amount if avg_amount and avg_amount > 0 else None, "recipient_age_days": recipient_age_days,
             "new_recipient": new_recipient, "new_device": new_device, "on_call": on_call, "location_change": location_change}
    try:
        r = statement.analyze_statement(data, file.filename or "", file.content_type or "", extra)
    except statement.StatementError as e:
        raise HTTPException(400, str(e))
    db.log_scan("fraud_detection", r["worst"]["level_code"], r["worst"]["score"], f"[sao kê {r['source']}] {r['summary']['total']} giao dịch")
    return with_kb(r, ["transaction", "account"], "sao kê giao dịch chuyển tiền bất thường")


@app.post("/api/bill-check")
def bill_check_api(file: UploadFile = File(...)):
    """Kiểm tra ảnh bill chuyển khoản có dấu hiệu giả / chỉnh sửa / do AI tạo."""
    from .bill_check import check_bill
    data = _read_upload(file, 15)
    tx, info, source = None, {}, "Chỉ phân tích pháp y ảnh"
    try:
        txs, source, info = statement.read_image(data, file.content_type or "image/png")
        tx = max(txs, key=lambda t: t["amount"]) if txs else None
    except statement.StatementError as e:
        info = {"read_error": str(e), "is_receipt": False}
    try:
        r = check_bill(data, tx, info)
    except Exception as e:
        if "cannot identify image" in str(e).lower():
            raise HTTPException(400, "Không đọc được ảnh. Hãy dùng ảnh JPG, PNG hoặc WEBP.")
        raise
    r.update({"module": "bill_check", "source": source, "read_error": info.get("read_error"),
              "extracted": {"Số tiền": f"{tx['amount']:,.0f} đ".replace(",", ".") if tx else None,
                            "Thời gian": tx["time"].strftime("%d/%m/%Y %H:%M") if tx else None,
                            "Người nhận": tx["counterparty"] if tx else None, "Nội dung": tx["description"] if tx else None,
                            "Số tiền bằng chữ": info.get("amount_in_words"), "Mã giao dịch": info.get("transaction_id"),
                            "Trạng thái": info.get("status")},
              "advice": r["how_to_verify"]})
    db.log_scan("bill_check", r["level_code"], r["score"], f"[bill] {file.filename}")
    return with_kb(r, "image", "hóa đơn chuyển khoản bill giả chỉnh sửa")


def _num(v: str) -> float | None:
    v = (v or "").replace(".", "").replace(",", "").replace("đ", "").replace(" ", "").strip()
    return float(v) if v.isdigit() else None


class WebsiteIn(BaseModel):
    url: str = Field(..., min_length=3, max_length=500)


class PhoneIn(BaseModel):
    phone: str = Field(..., min_length=3, max_length=30)
    context: str = Field("", max_length=3000)  # (tùy chọn) người gọi nói gì / tin nhắn gửi gì


class AccountIn(BaseModel):
    account: str = Field(..., min_length=3, max_length=30)
    bank: str = Field("", max_length=60)
    expected_name: str = Field("", max_length=120)
    shown_name: str = Field("", max_length=120)
    note: str = Field("", max_length=300)  # lý do / nội dung chuyển khoản
    amount: float | None = Field(None, ge=0)


class SocialIn(BaseModel):
    link: str = Field("", max_length=300)
    page_name: str = Field("", max_length=150)
    content: str = Field("", max_length=6000)
    beneficiary: str = Field("", max_length=150)
    official_site: str = Field("", max_length=200)
    page_info: dict | None = None  # điểm tin cậy hồ sơ trang: age_months, posts, money_ratio, loan_focus, avatar_face, interaction...


class EmailIn(BaseModel):
    sender: str = Field(..., min_length=3, max_length=200)
    subject: str = Field("", max_length=300)
    body: str = Field("", max_length=8000)


class ReportIn(BaseModel):
    type: str = Field(..., max_length=20)
    value: str = Field(..., min_length=3, max_length=300)
    category: str = Field("Khác", max_length=80)
    description: str = Field("", max_length=500)


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=30)


@app.post("/api/check/website")
def check_website(body: WebsiteIn):
    r = lookup.check_website(body.url)
    db.log_scan("website_check", r["level_code"], r["score"], body.url[:40])
    return with_kb(r, ["link"], "website giả mạo đường link lừa đảo " + body.url)


@app.post("/api/check/phone")
def check_phone(body: PhoneIn):
    r = lookup.check_phone(body.phone, body.context)
    db.log_scan("phone_check", r["level_code"], r["score"], body.phone[:4] + "***")
    return with_kb(r, ["phone", "call"], body.phone)


@app.post("/api/check/account")
def check_account(body: AccountIn):
    r = lookup.check_account(body.account, body.bank, body.expected_name, body.shown_name, body.note, body.amount)
    db.log_scan("account_check", r["level_code"], r["score"], body.account[:3] + "***")
    return with_kb(r, "account", "số tài khoản người thụ hưởng " + body.expected_name)


@app.post("/api/check/qr")
def check_qr(file: UploadFile | None = File(None), text: str = Form(""), expected_name: str = Form(""),
             expected_amount: str = Form(""), purpose: str = Form("")):
    if not file and not text.strip():
        raise HTTPException(400, "Hãy tải ảnh mã QR hoặc dán nội dung mã.")
    try:
        r = lookup.check_qr(_read_upload(file, 10) if file else None, text, expected_name, _num(expected_amount), purpose[:200])
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.log_scan("qr_check", r["level_code"], r["score"], "[QR]")
    return with_kb(r, "qr", "mã QR thanh toán")


FB_LINK_RE = re.compile(r"(^|[/.@])(facebook\.com|fb\.com|fb\.me|fb\.watch|m\.me|messenger\.com)(?=$|[/:?#])", re.I)
FB_LINK_MSG = ("Không nhận link Facebook (Facebook chặn đọc trang khi chưa đăng nhập nên link không giúp kiểm tra). "
               "Hãy tải ảnh chụp trang, dán nội dung bài đăng hoặc bấm chọn thông tin về trang.")


def _no_fb_link(link: str) -> str:
    link = (link or "").strip()
    if link and FB_LINK_RE.search(re.sub(r"^https?://", "", link.lower()).split()[0]):
        raise HTTPException(400, FB_LINK_MSG)
    return link


@app.post("/api/check/social")
def check_social(body: SocialIn):
    body.link = _no_fb_link(body.link)
    if not body.link and not body.content.strip() and not body.page_info and not body.page_name.strip():
        raise HTTPException(400, "Hãy nhập link web, dán nội dung, tải ảnh chụp trang hoặc bấm chọn thông tin về trang.")
    info = {k: v for k, v in (body.page_info or {}).items() if k in social_trust.FIELDS and isinstance(v, (str, int, float, bool))}
    r = lookup.check_social(body.link or "trang-khong-co-link", body.page_name, body.content, body.beneficiary, official_site=body.official_site, page_info=info)
    db.log_scan("social_check", r["level_code"], r["score"], body.link[:40])
    return with_kb(r, "social", body.page_name + " " + body.content + " " + body.link)


@app.post("/api/check/social-image")
async def check_social_image(file: UploadFile = File(...), link: str = Form(""), page_name: str = Form(""),
                             content: str = Form(""), beneficiary: str = Form(""), official_site: str = Form(""),
                             page_info: str = Form("")):
    """Ảnh chụp màn hình trang mạng xã hội → đọc chữ → phân tích như nội dung trang."""
    link = _no_fb_link(link)
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "Ảnh tối đa 10MB")
    try:
        text, reader = statement.image_to_text(raw, file.content_type or "image/png")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Không đọc được chữ trong ảnh: {e}")
    try:
        info = json.loads(page_info) if page_info.strip() else {}
        info = {k: v for k, v in info.items() if k in social_trust.FIELDS and isinstance(v, (str, int, float, bool))} if isinstance(info, dict) else {}
    except ValueError:
        info = {}
    vis = social_trust.vision_facts(raw, file.content_type or "image/png")
    r = lookup.check_social(link or "trang-khong-co-link", page_name, content[:6000], beneficiary, fetch=bool(link), image_text=text[:6000],
                           official_site=official_site[:200], page_info=info, vision_profile=vis)
    r["image_text"] = text[:3000]
    r["image_reader"] = reader
    db.log_scan("social_check", r["level_code"], r["score"], (link or "anh")[:40])
    return with_kb(r, "social", page_name + " " + text[:500])


@app.post("/api/check/email")
def check_email(body: EmailIn):
    r = lookup.check_email(body.sender, body.subject, body.body)
    db.log_scan("email_check", r["level_code"], r["score"], body.sender[:40])
    return with_kb(r, ["message", "link"], body.subject + " " + body.body)


@app.post("/api/check/email-raw")
async def check_email_raw(file: UploadFile | None = File(None), raw: str = Form("")):
    """Header gốc (dán) hoặc file .eml → SPF / DKIM / DMARC + người gửi + link + nội dung."""
    data = await file.read() if file else raw.encode("utf-8", "ignore")
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "File thư tối đa 5MB")
    if not data.strip() or b":" not in data[:2000]:
        raise HTTPException(400, "Hãy dán header gốc của thư (Gmail: ⋮ → Hiển thị bản gốc) hoặc tải file .eml.")
    try:
        r = lookup.check_email("", raw=data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.log_scan("email_check", r["level_code"], r["score"], (r.get("info", {}).get("Người gửi") or "")[:40])
    return with_kb(r, ["message", "link"], str(r.get("info", {}).get("Tiêu đề", "")))


@app.post("/api/ocr")
async def ocr_image(file: UploadFile = File(...)):
    """Ảnh chụp màn hình (tải lên / dán Ctrl+V / kéo thả) → chữ trong ảnh, để công cụ phân tích tiếp."""
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "Ảnh tối đa 10MB")
    try:
        text, reader = statement.image_to_text(raw, file.content_type or "image/png")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Không đọc được chữ trong ảnh: {e}")
    if not text.strip():
        raise HTTPException(400, "Không thấy chữ trong ảnh. Hãy chụp rõ hơn.")
    return {"text": text[:8000], "reader": reader}


@app.get("/api/risk/config")
def risk_config():
    """Bộ trọng số đang dùng (cho trang SAFE Risk Calculator)."""
    return risk_engine.config()


@app.get("/api/evidence/{eid}")
def get_evidence(eid: str):
    ev = risk_engine.get_evidence(eid[:20])
    if not ev:
        raise HTTPException(404, "Không tìm thấy bản ghi bằng chứng (máy chủ miễn phí có thể đã khởi động lại).")
    return ev


@app.post("/api/reports")
def add_report(body: ReportIn):
    try:
        return reports.add_report(body.type, body.value, body.category, body.description)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/reports/stats")
def report_stats():
    return reports.stats()


ADMIN_KEY = os.getenv("ADMIN_KEY", "").strip()


def _check_admin(key: str | None):
    if not ADMIN_KEY:
        raise HTTPException(403, "Chưa bật quản trị: đặt biến môi trường ADMIN_KEY trên máy chủ (backend/.env hoặc Render).")
    if (key or "").strip() != ADMIN_KEY:
        raise HTTPException(401, "Sai mã quản trị.")


@app.get("/api/knowledge/status")
def knowledge_status():
    st = knowledge.status()
    st["admin_enabled"] = bool(ADMIN_KEY)
    return st


@app.get("/api/knowledge/search")
def knowledge_search(q: str, domain: str | None = None, k: int = 5):
    return knowledge.search(q, domain, k=min(k, 10))


@app.post("/api/admin/knowledge")
def admin_upload_knowledge(file: UploadFile = File(...), x_admin_key: str | None = Header(None)):
    """Tải tài liệu mới cho AI học (PDF, Word, Markdown, TXT): tự chia đoạn, phân loại theo công cụ, trích câu mẫu."""
    _check_admin(x_admin_key)
    data = _read_upload(file, 20)
    try:
        return knowledge.add_document(data, file.filename or "tai-lieu.txt")
    except ValueError as e:
        raise HTTPException(400, str(e))


_retrain: dict = {"running": False, "last": None, "error": None}


def _do_retrain():
    from . import analyzers
    from .train import main as train_main
    try:
        train_main()
        analyzers._models = None
        with open(os.path.join(MODEL_DIR, "metrics.json"), encoding="utf-8") as f:
            m = json.load(f)
        _retrain.update(last=m.get("trained_at"), error=None, realistic=m.get("realistic", {}).get("system"))
    except Exception as e:
        _retrain["error"] = str(e)
    finally:
        _retrain["running"] = False


@app.post("/api/admin/retrain")
def admin_retrain(x_admin_key: str | None = Header(None)):
    """Huấn luyện lại mô hình với câu mẫu trích từ tài liệu mới (chạy nền, khoảng 1–2 phút)."""
    _check_admin(x_admin_key)
    if not _retrain["running"]:
        import threading
        _retrain["running"] = True
        threading.Thread(target=_do_retrain, daemon=True).start()
    return _retrain


@app.get("/api/admin/retrain")
def admin_retrain_status():
    return _retrain


@app.post("/api/chat")
def chat_api(body: ChatIn):
    return chatbot.chat(body.message, body.history)


@app.post("/api/fraud-check")
def fraud_check(body: TransactionIn):
    r = analyze_transaction(body.model_dump())
    db.log_scan("fraud_detection", r["level_code"], r["score"], f"{body.amount:,.0f} VND lúc {body.hour}h")
    return with_kb(r, ["transaction", "account"], body.note or "giao dịch chuyển tiền")


@app.get("/api/metrics")
def metrics():
    with open(os.path.join(MODEL_DIR, "metrics.json"), encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/stats")
def stats():
    # Không trả nội dung người dùng đã nhập (có thể chứa SĐT, OTP...) – chỉ số liệu tổng hợp.
    return db.stats()
