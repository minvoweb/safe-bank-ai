"""Kiểm thử Knowledge Base (RAG), luật cuộc gọi mới, Fanpage, ảnh AI giả màn hình, bảng tiêu chí bill, chatbot."""
import io
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import analyzers, chat, knowledge, lookup, main, reports
from app.evaluate import evaluate_realistic

c = TestClient(main.app)


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "SQLITE_PATH", str(tmp_path / "r.db"))
    monkeypatch.setattr(lookup, "domain_age_days", lambda d: None)
    monkeypatch.setattr(chat, "GROQ_API_KEY", "")


def test_kb_loads_all_formats_and_classifies():
    st = c.get("/api/knowledge/status").json()
    files = {f["file"] for f in st["files"]}
    assert any(f.endswith(".pdf") for f in files) and any(f.endswith(".docx") for f in files) and "12_scenarios.jsonl" in files
    assert st["total_chunks"] > 50 and st["examples"] >= 5
    assert st["by_domain"]["Mạng xã hội / Fanpage"] > 0 and st["by_domain"]["Ảnh / hóa đơn"] > 0


def test_kb_search_respects_domain():
    hits = knowledge.search("hóa đơn chuyển khoản bị sửa số tiền", "image", k=3)
    assert hits and all("Ảnh / hóa đơn" in h["domains"] for h in hits)
    assert knowledge.search("fanpage hỗ trợ lấy lại tiền", "social", k=2)


def test_tool_results_carry_knowledge():
    r = c.post("/api/trust-check", json={"transcript": "Tôi là công an, anh chuyển toàn bộ tiền vào tài khoản tạm giữ, không được nói với ai"}).json()
    assert r["knowledge"] and r["level"] in ("Rủi ro rất cao", "Cảnh báo khẩn cấp") and r["scenarios"]


def test_admin_upload_requires_key(tmp_path, monkeypatch):
    doc = "# Lừa đảo mới\n\nTin nhắn mẫu: \"Chúc mừng bạn nhận gói hỗ trợ 5 triệu, chuyển trước phí hồ sơ 300 nghìn để nhận ngay hôm nay.\"\n" * 2
    monkeypatch.setattr(main, "ADMIN_KEY", "")
    assert c.post("/api/admin/knowledge", files={"file": ("a.md", doc.encode(), "text/markdown")}).status_code == 403
    monkeypatch.setattr(main, "ADMIN_KEY", "bi-mat")
    assert c.post("/api/admin/knowledge", files={"file": ("a.md", doc.encode())}, headers={"X-Admin-Key": "sai"}).status_code == 401
    monkeypatch.setattr(knowledge, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(knowledge, "KB_DIR", str(tmp_path.parent))
    r = c.post("/api/admin/knowledge", files={"file": ("lua-dao-moi.md", doc.encode())}, headers={"X-Admin-Key": "bi-mat"})
    assert r.status_code == 200, r.text
    assert r.json()["chunks"] >= 1 and r.json()["examples"] == 1
    knowledge.ensure_loaded(force=True)


def test_realistic_set_and_no_false_alarm_on_bank_reminder():
    r = evaluate_realistic()
    assert r["system"]["recall"] == 1.0 and r["system"]["accuracy"] >= 0.95
    ok = analyzers.analyze_message("OTP cua ban la 482913. Tuyet doi khong cung cap ma nay cho bat ky ai, ke ca nhan vien ngan hang.")
    assert ok["level_code"] == "low"


@pytest.mark.parametrize("text", [
    "a lo e la nhan vien ngan hang tk cua chi bi khoa chi doc ma o te pe e mo khoa cho",
    "tao có video nóng của mày chuyển hai mươi triệu không tao phát tán cho gia đình mày",
])
def test_stt_style_calls_are_high(text):
    assert analyzers.analyze_call(text)["level_code"] == "high"


def test_fanpage_with_content():
    r = c.post("/api/check/social", json={"link": "facebook.com/hotrothuhoitien.vn", "page_name": "Hỗ trợ thu hồi tiền bị lừa",
                                          "content": "Cam kết lấy lại 100% tiền, chị đóng phí hồ sơ 2 triệu và gửi mã OTP để bên em xác minh"}).json()
    assert r["level_code"] == "high" and r["breakdown"] and r["limits"] and r["knowledge"]
    plain = c.post("/api/check/social", json={"link": "facebook.com/tiem.banh.nho.cua.lan"}).json()
    assert plain["level_code"] == "low"


def _doc_image(noise: float) -> bytes:
    rng = np.random.default_rng(0)
    img = Image.new("RGB", (600, 900), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 600, 120], fill=(20, 120, 60))
    for i in range(12):
        d.text((40, 160 + i * 55), f"Dong thong tin {i}: 1.000.000 VND", fill="black")
    a = np.asarray(img).astype(np.float32)
    if noise:
        a = np.clip(a + rng.normal(0, noise, a.shape), 0, 255)
    buf = io.BytesIO()
    Image.fromarray(a.astype(np.uint8)).save(buf, "PNG")
    return buf.getvalue()


def test_ai_like_screenshot_flagged_and_real_one_not():
    fake = c.post("/api/image-check", files={"file": ("a.png", _doc_image(1.5), "image/png")}).json()
    real = c.post("/api/image-check", files={"file": ("b.png", _doc_image(0), "image/png")}).json()
    assert fake["screen_noise"] and not real["screen_noise"]
    assert fake["score"] > real["score"] and fake["looks_like_document"]
    assert real["level"] == "Rủi ro trung bình" and real["verdict"].startswith("Chưa xác định")


def test_bill_criteria_table():
    r = c.post("/api/bill-check", files={"file": ("b.png", _doc_image(1.5), "image/png")}).json()
    assert [x["code"] for x in r["criteria"]] == [f"R{i:02d}" for i in range(1, 11)]
    assert r["criteria"][-1]["status"] == "Chưa xác minh" and len(r["questions"]) == 3
    assert r["level_code"] != "low"


def test_chat_emergency_and_sources():
    r = c.post("/api/chat", json={"message": "Tôi lỡ đọc mã OTP cho người xưng nhân viên ngân hàng rồi"}).json()
    assert r["emergency"] and r["reply"].index("Xử lý ngay") < r["reply"].index("Đánh giá")
    assert r["sources"] and "Độ chắc chắn" in r["reply"]
