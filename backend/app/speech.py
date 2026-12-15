"""
Chuyển giọng nói (file ghi âm cuộc gọi) thành văn bản tiếng Việt.

Hai cách, tự chọn theo cấu hình:

1. Groq Cloud (khuyên dùng khi demo, nhất là bản online trên Render)
   - Đặt biến môi trường GROQ_API_KEY (tạo miễn phí tại https://console.groq.com/keys).
   - Dùng mô hình Whisper large-v3 (lớn nhất của OpenAI), nghe tiếng Việt tốt, chỉ mất 1–3 giây.
   - Nếu Groq lỗi (mất mạng, hết lượt miễn phí...) sẽ tự chuyển sang cách 2.

2. Chạy ngay trên máy (offline, không cần tài khoản) bằng faster-whisper
   - Mặc định dùng PhoWhisper-small: mô hình Whisper được VinAI huấn luyện thêm 844 giờ
     tiếng Việt, nghe tiếng Việt tốt hơn nhiều so với Whisper gốc cùng kích thước.
   - Lần đầu tự tải mô hình (~1GB) từ Hugging Face. Mô hình được nạp sẵn khi backend
     khởi động nên lần phân tích đầu tiên không phải chờ.

Biến môi trường:
  GROQ_API_KEY      khóa Groq (bỏ trống = chỉ chạy trên máy)
  GROQ_MODEL        whisper-large-v3 (mặc định, chính xác nhất) | whisper-large-v3-turbo
  WHISPER_MODEL     mô hình chạy trên máy. Mặc định qbsmlabs/PhoWhisper-small.
                    Có thể dùng: base, small, large-v3-turbo, qbsmlabs/PhoWhisper-medium (chậm hơn, chính xác hơn)
  WHISPER_BEAM      1 = nhanh nhất (mặc định), 5 = chính xác hơn một chút nhưng chậm hơn
  WHISPER_PRELOAD   1 = nạp mô hình sẵn khi khởi động (mặc định), 0 = chỉ nạp khi cần
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import net

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "whisper-large-v3")
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

MODEL_NAME = os.getenv("WHISPER_MODEL", "qbsmlabs/PhoWhisper-small")
BEAM = int(os.getenv("WHISPER_BEAM", "1"))
PRELOAD = os.getenv("WHISPER_PRELOAD", "1") != "0"
MAX_SECONDS = int(os.getenv("MAX_AUDIO_SECONDS", "600"))
# Gợi ý từ vựng để mô hình nghe đúng các từ hay gặp trong cuộc gọi ngân hàng
PROMPT = ("Cuộc gọi điện thoại tiếng Việt. Ngân hàng, tài khoản, mã OTP, chuyển tiền, công an, "
          "Vietcombank, Techcombank, BIDV, Zalo, căn cước, tài khoản an toàn, giao dịch.")

_model = None
_lock = threading.Lock()


class SpeechUnavailable(RuntimeError):
    pass


def local_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def available() -> bool:
    return bool(GROQ_API_KEY) or local_available()


def engine_name() -> str:
    return f"Groq {GROQ_MODEL}" if GROQ_API_KEY else MODEL_NAME


# ---------------------------------------------------------------------------
# Cách 1: Groq Cloud
# ---------------------------------------------------------------------------
def _groq(path: str) -> dict:
    boundary = uuid.uuid4().hex
    fields = {"model": GROQ_MODEL, "language": "vi", "response_format": "verbose_json",
              "temperature": "0", "prompt": PROMPT}
    body = b""
    for k, v in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    name = os.path.basename(path)
    with open(path, "rb") as f:
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 f"Content-Type: application/octet-stream\r\n\r\n").encode() + f.read() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(GROQ_URL, data=body, method="POST", headers={
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": "safe-bank-ai/1.0",
    })
    t0 = time.time()
    net.groq_take()
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read())
    segs = [{"start": round(s.get("start", 0), 1), "end": round(s.get("end", 0), 1), "text": s.get("text", "").strip()}
            for s in data.get("segments") or []]
    return {
        "text": (data.get("text") or "").strip(),
        "duration": round(float(data.get("duration") or 0), 1),
        "seconds": round(time.time() - t0, 1),
        "segments": segs,
        "model": f"Groq {GROQ_MODEL}",
    }


# ---------------------------------------------------------------------------
# Cách 2: chạy trên máy (faster-whisper)
# ---------------------------------------------------------------------------
def _get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as e:
                    raise SpeechUnavailable("Chưa cài thư viện faster-whisper. Chạy: pip install -r requirements.txt") from e
                print(f"Đang nạp mô hình nhận dạng giọng nói '{MODEL_NAME}' (lần đầu sẽ tải về, ~1GB)...")
                try:
                    _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8",
                                          cpu_threads=max(1, (os.cpu_count() or 4)))
                except Exception as e:
                    raise SpeechUnavailable(
                        "Không tải được mô hình nhận dạng giọng nói. Lần chạy đầu cần Internet "
                        f"(truy cập huggingface.co). Chi tiết: {e}") from e
                print("Mô hình nhận dạng giọng nói đã sẵn sàng.")
    return _model


def preload_in_background():
    """Nạp mô hình ngay khi backend khởi động để người dùng không phải chờ ở lần đầu."""
    if PRELOAD and local_available():
        def _run():
            try:
                _get_model()
            except Exception as e:
                print("Chưa nạp được mô hình giọng nói:", e)
        threading.Thread(target=_run, daemon=True).start()


def _local(path: str) -> dict:
    model = _get_model()
    t0 = time.time()
    # Mô hình PhoWhisper được tinh chỉnh không dùng prompt; thêm prompt dễ làm nó "bịa" chữ
    prompt = None if "phowhisper" in MODEL_NAME.lower() else PROMPT
    segments, info = model.transcribe(
        path, language="vi", task="transcribe", beam_size=BEAM, initial_prompt=prompt,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False, without_timestamps=False,
    )
    if info.duration > MAX_SECONDS:
        raise ValueError(f"File ghi âm dài {info.duration/60:.1f} phút, vượt giới hạn {MAX_SECONDS//60} phút.")
    segs = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()} for s in segments]
    return {
        "text": " ".join(s["text"] for s in segs).strip(),
        "duration": round(info.duration, 1),
        "seconds": round(time.time() - t0, 1),
        "segments": segs,
        "model": MODEL_NAME.split("/")[-1],
    }


def transcribe(path: str) -> dict:
    """Trả về {'text', 'duration', 'seconds', 'segments', 'model'}."""
    if GROQ_API_KEY:
        try:
            return _groq(path)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="ignore")[:300]
            print(f"Groq lỗi {e.code}: {detail} → chuyển sang chạy trên máy")
            if not local_available():
                raise SpeechUnavailable(f"Dịch vụ Groq báo lỗi {e.code}. Kiểm tra GROQ_API_KEY.") from e
        except Exception as e:
            print("Groq lỗi:", e, "→ chuyển sang chạy trên máy")
            if not local_available():
                raise SpeechUnavailable("Không kết nối được Groq.") from e
    return _local(path)
