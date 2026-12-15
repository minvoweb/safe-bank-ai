"""Kiểm thử luồng tải ghi âm. Bước nhận dạng giọng nói được thay bằng bản giả (không cần tải mô hình)."""
import io
import math
import struct
import wave

from fastapi.testclient import TestClient

from app import main, speech

c = TestClient(main.app)


def _wav_bytes(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(int(seconds * rate))))
    return buf.getvalue()


def test_audio_upload_scam(monkeypatch):
    fake = "Alo em là nhân viên ngân hàng, anh đọc giúp em mã OTP vừa gửi về để hủy giao dịch gấp"
    monkeypatch.setattr(speech, "transcribe", lambda p: {"text": fake, "duration": 8.0, "seconds": 1.0, "segments": [], "model": "fake"})
    r = c.post("/api/trust-check/audio", files={"file": ("goi.wav", _wav_bytes(), "audio/wav")}, data={"caller": "0987654321"})
    assert r.status_code == 200
    d = r.json()
    assert d["transcript"] == fake and d["level_code"] == "high"


def test_audio_rejects_non_audio():
    r = c.post("/api/trust-check/audio", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_audio_decoding():
    """faster-whisper tự giải mã được file âm thanh (không cần ffmpeg riêng)."""
    from faster_whisper.audio import decode_audio
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(_wav_bytes(2.0)); p = f.name
    assert abs(len(decode_audio(p)) / 16000 - 2.0) < 0.05
