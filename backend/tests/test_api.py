"""Kiểm thử tự động API. Chạy: pytest -q (trong thư mục backend)."""
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)

SCAM_SMS = [
    "[Vietcombank] Tài khoản của quý khách đã bị tạm khóa. Vui lòng xác thực ngay tại http://vcb-xacthuc.xyz/login",
    "Chúc mừng bạn trúng thưởng 10.000.000đ, nhận thưởng tại bit.ly/abc và cung cấp mã OTP",
    "Viec nhe luong cao, lam tai nha, lien he Zalo 0912345678 de nhan nhiem vu",
]
SAFE_SMS = [
    "Chiều nay 3h họp nhóm ở thư viện nha mọi người",
    "Mã OTP của bạn là 482913. Tuyệt đối KHÔNG cung cấp mã này cho bất kỳ ai.",
    "Mẹ ơi tối nay con về muộn, mẹ ăn cơm trước nhé.",
]


def test_health():
    assert c.get("/api/health").json()["status"] == "ok"


def test_scam_messages_high():
    for t in SCAM_SMS:
        r = c.post("/api/scam-check", json={"text": t}).json()
        assert r["level_code"] in ("medium", "high"), (t, r["score"])
        assert r["signals"] and r["advice"]


def test_safe_messages_low():
    for t in SAFE_SMS:
        r = c.post("/api/scam-check", json={"text": t}).json()
        assert r["level_code"] == "low", (t, r["score"])


def test_url_only():
    r = c.post("/api/scam-check", json={"url": "https://vietcombank.com.vn"}).json()
    assert r["level_code"] != "high" and r["verification"]["ownership"]["status"] == "verified"
    r = c.post("/api/scam-check", json={"url": "http://192.168.10.5/vcb/otp"}).json()
    assert r["level_code"] != "low" and r["risk"]["object"] == "website"  # chỉ có link → chấm theo bảng Website


def test_empty_rejected():
    assert c.post("/api/scam-check", json={"text": " "}).status_code == 400


def test_trust_check():
    bad = c.post("/api/trust-check", json={"transcript": "Em là nhân viên ngân hàng, anh đọc giúp em mã OTP để hủy giao dịch gấp", "caller": "0987654321"}).json()
    assert bad["level_code"] == "high" and bad["impersonation_suspected"]
    ok = c.post("/api/trust-check", json={"transcript": "Phòng khám nha khoa gọi nhắc lịch hẹn của chị lúc 9h sáng mai"}).json()
    assert ok["level_code"] == "low"


def test_fraud_check():
    bad = c.post("/api/fraud-check", json={"amount": 50_000_000, "avg_amount": 1_500_000, "hour": 23, "new_recipient": True,
                                           "recipient_age_days": 3, "tx_last_24h": 4, "on_call": True, "note": "tam giu"}).json()
    assert bad["level_code"] == "high"
    ok = c.post("/api/fraud-check", json={"amount": 300_000, "avg_amount": 1_500_000, "hour": 12, "recipient_age_days": 900,
                                          "tx_last_24h": 1}).json()
    assert ok["level_code"] == "low"


def test_metrics_and_stats():
    assert "sms" in c.get("/api/metrics").json()
    assert "total" in c.get("/api/stats").json()
