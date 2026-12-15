"""SAFE BANK AI – API backend (FastAPI)."""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager

import tempfile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import db, speech
from .analyzers import analyze_call, analyze_message, analyze_transaction, models
from .train import MODEL_DIR

@asynccontextmanager
async def lifespan(_app):
    models()  # nạp (hoặc huấn luyện lần đầu) mô hình khi khởi động
    yield


app = FastAPI(title="SAFE BANK AI API", version="1.0.0", lifespan=lifespan,
              description="API phân tích rủi ro lừa đảo – bản demo cuộc thi (dữ liệu giả lập).")

origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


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
            "speech": speech.available(), "whisper_model": speech.MODEL_NAME}


@app.post("/api/scam-check")
def scam_check(body: MessageIn):
    if not body.text.strip() and not (body.url or "").strip():
        raise HTTPException(400, "Vui lòng nhập tin nhắn hoặc đường link.")
    r = analyze_message(body.text, body.url)
    db.log_scan("scam_checker", r["level_code"], r["score"], body.text or body.url or "")
    return r


@app.post("/api/trust-check")
def trust_check(body: CallIn):
    r = analyze_call(body.transcript, body.caller)
    db.log_scan("trust_check", r["level_code"], r["score"], body.transcript)
    return r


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
    r = analyze_call(stt["text"], caller)
    db.log_scan("trust_check", r["level_code"], r["score"], "[ghi âm] " + stt["text"])
    return {**r, "transcript": stt["text"], "segments": stt["segments"], "audio_duration": stt["duration"],
            "transcribe_seconds": stt["seconds"], "whisper_model": stt["model"]}


@app.post("/api/fraud-check")
def fraud_check(body: TransactionIn):
    r = analyze_transaction(body.model_dump())
    db.log_scan("fraud_detection", r["level_code"], r["score"], f"{body.amount:,.0f} VND lúc {body.hour}h")
    return r


@app.get("/api/metrics")
def metrics():
    with open(os.path.join(MODEL_DIR, "metrics.json"), encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/stats")
def stats():
    return {**db.stats(), "recent": db.recent(10)}
