"""
Chuyển giọng nói (file ghi âm cuộc gọi) thành văn bản tiếng Việt.

Dùng faster-whisper (mô hình Whisper mã nguồn mở của OpenAI, bản tối ưu cho CPU):
- Miễn phí, chạy hoàn toàn trên máy, không cần API key.
- Lần đầu sử dụng sẽ tự tải mô hình từ Hugging Face (base ~140MB, small ~460MB) rồi lưu lại.
- Tự giải mã mp3, m4a, wav, ogg, webm, aac, mp4... (không cần cài ffmpeg riêng).

Biến môi trường WHISPER_MODEL: tiny | base | small (mặc định) | medium.
Mô hình càng lớn càng chính xác nhưng càng chậm và tốn RAM.
"""
from __future__ import annotations

import os
import threading
import time

MODEL_NAME = os.getenv("WHISPER_MODEL", "small")
MAX_SECONDS = int(os.getenv("MAX_AUDIO_SECONDS", "600"))
# Gợi ý từ vựng để mô hình nghe đúng các từ hay gặp trong cuộc gọi ngân hàng
PROMPT = "Cuộc gọi điện thoại tiếng Việt về ngân hàng, tài khoản, mã OTP, chuyển tiền, công an, Zalo."

_model = None
_lock = threading.Lock()


class SpeechUnavailable(RuntimeError):
    pass


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as e:
                    raise SpeechUnavailable("Chưa cài thư viện faster-whisper. Chạy: pip install -r requirements.txt") from e
                print(f"Đang tải mô hình nhận dạng giọng nói Whisper '{MODEL_NAME}' (chỉ lần đầu)...")
                try:
                    _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
                except Exception as e:
                    raise SpeechUnavailable(
                        "Không tải được mô hình Whisper. Kiểm tra kết nối Internet ở lần chạy đầu tiên "
                        f"(cần truy cập huggingface.co). Chi tiết: {e}") from e
    return _model


def transcribe(path: str) -> dict:
    """Trả về {'text', 'duration', 'seconds', 'segments'}."""
    model = _get_model()
    t0 = time.time()
    segments, info = model.transcribe(path, language="vi", beam_size=5, vad_filter=True, initial_prompt=PROMPT)
    if info.duration > MAX_SECONDS:
        raise ValueError(f"File ghi âm dài {info.duration/60:.1f} phút, vượt giới hạn {MAX_SECONDS//60} phút.")
    segs = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()} for s in segments]
    return {
        "text": " ".join(s["text"] for s in segs).strip(),
        "duration": round(info.duration, 1),
        "seconds": round(time.time() - t0, 1),
        "segments": segs,
        "model": MODEL_NAME,
    }
