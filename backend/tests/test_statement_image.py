"""Kiểm thử đọc sao kê, ảnh giao dịch và kiểm tra ảnh AI (dùng file mẫu trong frontend/public/mau)."""
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import image_check, main, statement

c = TestClient(main.app)
MAU = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "mau")


@pytest.mark.parametrize("s,exp", [("1.500.000", 1500000), ("1,500,000", 1500000), ("1.500.000,00", 1500000),
                                   ("1,500,000.50", 1500000.5), ("-25.000.000 VND", -25000000), ("(200,000)", -200000),
                                   ("350000", 350000), ("12.5", 12.5), ("", None), ("abc", None)])
def test_parse_amount(s, exp):
    assert statement.parse_amount(s) == exp


@pytest.mark.parametrize("name", ["sao-ke-mau.csv", "sao-ke-mau.xlsx", "sao-ke-mau.pdf"])
def test_statement_files(name):
    with open(os.path.join(MAU, name), "rb") as f:
        r = c.post("/api/statement-check", files={"file": (name, f.read())})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["summary"]["total"] == 52 and d["summary"]["incoming"] == 1
    top3 = d["transactions"][:3]  # 3 giao dịch lừa đảo đêm 13/12 nằm trên cùng
    assert all(t["level_code"] == "high" for t in top3)
    assert d["summary"]["by_level"]["high"] == 3
    coffee = [t for t in d["transactions"] if "Highlands" in t["description"]]
    assert coffee and all(t["level_code"] == "low" for t in coffee)


def test_extra_flags_apply_to_latest():
    rows = "Ngày,Ghi nợ,Ghi có,Diễn giải\n" + "\n".join(f"0{i}/12/2026 10:00,200000,,an trua" for i in range(1, 8))
    rows += "\n08/12/2026 14:00,2000000,,chuyen tien cho ban"
    base = c.post("/api/statement-check", files={"file": ("s.csv", rows.encode())}).json()
    flagged = c.post("/api/statement-check", files={"file": ("s.csv", rows.encode())},
                     data={"on_call": "true", "new_device": "true", "recipient_age_days": "2"}).json()
    assert flagged["transactions"][0]["score"] > base["transactions"][0]["score"]


def test_screenshot_text_parser():
    text = "Chuyển tiền thành công\n-25.000.000 VND\nThời gian\n13/12/2026 23:47:15\nNgười nhận\nTRAN THI MAI\nNội dung\nCHUYEN TIEN GAP"
    t = statement.screenshot_from_text(text)[0]
    assert t["amount"] == 25_000_000 and t["time"].hour == 23 and t["counterparty"] == "TRAN THI MAI"
    r = statement.evaluate([t], {"avg_amount": 1_000_000, "on_call": True})
    assert r["transactions"][0]["level_code"] == "high"


class _Vision(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        content = '<think>...</think>{"transactions":[{"time":"13/12/2026 23:47","amount":25000000,"direction":"out","counterparty":"TRAN THI MAI","description":"CHUYEN TIEN GAP"}]}'
        out = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_groq_vision(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Vision)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    monkeypatch.setattr(statement, "GROQ_API_KEY", "k")
    monkeypatch.setattr(statement, "GROQ_CHAT_URL", f"http://127.0.0.1:{srv.server_port}/")
    with open(os.path.join(MAU, "anh-giao-dich-mau.png"), "rb") as f:
        r = c.post("/api/statement-check", files={"file": ("a.png", f.read(), "image/png")}, data={"avg_amount": "1000000"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"].startswith("Groq") and d["transactions"][0]["amount"] == 25_000_000


def test_image_ai_metadata():
    with open(os.path.join(MAU, "anh-ai-mau.png"), "rb") as f:
        d = c.post("/api/image-check", files={"file": ("ai.png", f.read())}).json()
    assert d["level_code"] == "high" and d["ela_image"].startswith("data:image/png")


def _photo_with_exif():
    rng = np.random.default_rng(0)
    base = np.linspace(60, 200, 800)[None, :, None].repeat(600, 0).repeat(3, 2)
    img = Image.fromarray(np.clip(base + rng.normal(0, 9, base.shape), 0, 255).astype(np.uint8))
    exif = Image.Exif()
    exif[0x010F] = "Canon"; exif[0x0110] = "Canon EOS 90D"
    ifd = exif.get_ifd(0x8769)
    ifd[0x829A] = (1, 125); ifd[0x829D] = (56, 10); ifd[0x8827] = 400; ifd[0x9003] = "2026:12:01 10:00:00"
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=92, exif=exif)
    return buf.getvalue()


def test_image_camera_photo_low():
    d = c.post("/api/image-check", files={"file": ("p.jpg", _photo_with_exif())}).json()
    assert d["level_code"] == "low", d
    assert any("máy chụp thật" in s for s in d["safe_signals"])


def test_image_model_labels(monkeypatch):
    monkeypatch.setenv("AI_DETECTOR", "0")  # kiểm tra nhánh mô hình transformers tùy chọn
    monkeypatch.setattr(image_check, "model_installed", lambda: True)
    monkeypatch.setattr(image_check, "_get_pipe", lambda: (lambda img, top_k=None: [{"label": "artificial", "score": 0.9}, {"label": "human", "score": 0.1}]))
    d = c.post("/api/image-check", files={"file": ("p.jpg", _photo_with_exif())}).json()
    assert d["ml_probability"] == 0.9 and d["level_code"] in ("medium", "high")


def test_bad_files():
    assert c.post("/api/image-check", files={"file": ("x.jpg", b"not an image")}).status_code == 400
    assert c.post("/api/statement-check", files={"file": ("x.docx", b"abc")}).status_code == 400


def test_commfor_detector_runs():
    """Mô hình Community Forensics (NumPy) chạy được và trả xác suất 0–1 (bỏ qua nếu chưa có trọng số)."""
    import os
    import pytest
    from app import ai_detector
    if not os.path.exists(ai_detector.WEIGHTS):
        pytest.skip("chưa tải trọng số")
    p = ai_detector.predict(_photo_with_exif())
    assert p is not None and 0.0 <= p <= 1.0
