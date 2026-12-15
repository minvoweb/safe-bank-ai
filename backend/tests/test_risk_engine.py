"""Risk Engine (R = Σ W×S/4), Evidence Engine, khung 3 chiều xác minh, email header/.eml, danh tiếng URL, OCR."""
from fastapi.testclient import TestClient

from app import lookup, reputation, risk_engine, statement
from app.main import app
from app.risk_engine import Risk

c = TestClient(app)

EML = b"""Return-Path: <bounce@mailer-xyz.ru>
Authentication-Results: mx.google.com;
       spf=fail smtp.mailfrom=bounce@mailer-xyz.ru;
       dkim=none;
       dmarc=fail (p=REJECT) header.from=vietcombank.com.vn
Received: from mailer-xyz.ru (unknown [1.2.3.4]) by mx.google.com
From: "Vietcombank" <no-reply@vietcombank.com.vn>
Reply-To: hotro.vcb@gmail.com
Subject: Tai khoan bi tam khoa
Content-Type: text/html; charset=utf-8

<p>Tai khoan bi tam khoa. Vui long nhap ma OTP tai <a href="http://vcb-xacthuc.xyz/login">https://vietcombank.com.vn</a> trong 24h.</p>
"""

GOOD = b"""Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=vietcombank.com.vn; dkim=pass header.d=vietcombank.com.vn; dmarc=pass header.from=vietcombank.com.vn
From: Vietcombank <info@vietcombank.com.vn>
Subject: Thong bao bieu phi
Content-Type: text/plain; charset=utf-8

Kinh gui quy khach, bieu phi moi ap dung tu thang sau. Chi tiet xem tren ung dung chinh thuc.
"""


def test_formula_matches_spec_example():
    # Ví dụ trong đặc tả: 30×4/4 + 25×3/4 + 20×4/4 + 15×3/4 + 10×2/4 = 85
    rk = Risk("website")
    for crit, s in [("phishing_feed", 4), ("brand_impersonation", 3), ("sensitive_collection", 4), ("suspicious_domain", 3), ("content_conflict", 2)]:
        rk.hit(crit, s, "x")
    r = rk.compute()
    assert r["score"] == 85 and r["level"] == "Rủi ro rất cao" and r["coverage"] == 100


def test_unknown_is_not_zero_and_weights_sum_100():
    cfg = risk_engine.config()
    for k, o in cfg["objects"].items():
        assert sum(x["weight"] for x in o["criteria"]) == 100, k
    rk = Risk("phone")
    rk.checked("verified_report", "ok")
    r = rk.compute()
    assert r["score"] == 0 and r["score_max"] == 70 and r["insufficient_data"] and r["level"].startswith("Chưa đủ dữ liệu")
    assert [x["s"] for x in r["rows"]].count(None) == 4


def test_emergency_and_confidence_separate():
    rk = Risk("phone")
    rk.hit("otp_request", 4, "đòi OTP")
    rk.emergency("Có yêu cầu cung cấp mã OTP")
    r = rk.compute()
    # Điểm theo công thức vẫn là 15, nhưng cảnh báo khẩn cấp áp sàn 75 (đã duyệt, lệch đặc tả)
    assert r["formula_score"] == 15 and r["score"] == 75 and r["floor"]["reasons"]
    assert r["level_code"] == "high" and r["level"] == "Cảnh báo khẩn cấp"
    conf = rk.confidence()
    assert conf["level"] == "Thấp" and "KHÔNG nhân" in conf["note"]


def test_verification_never_collapses_to_safe():
    rk = Risk("account")
    rk.hit("multi_reports", 4, "nhiều phản ánh", tier="community")
    rk.hit("verified_warning", 4, "có cảnh báo", tier="sample_db")
    out = rk.result(("verified", "tồn tại"), ("verified", "tên khớp"))
    v = out["verification"]
    assert v["ownership"]["status"] == "verified" and v["overall"]["status"] == "suspicious"
    assert "KHÔNG có nghĩa là an toàn" in v["summary"]
    ev = c.get(f"/api/evidence/{out['evidence']['id']}").json()
    assert ev["risk"]["score"] == out["risk"]["score"] and ev["items"]


def test_email_raw_eml_spoofed():
    r = c.post("/api/check/email-raw", files={"file": ("thu.eml", EML, "message/rfc822")}).json()
    rows = {x["id"]: x["s"] for x in r["risk"]["rows"]}
    assert rows["auth_fail"] == 4 and rows["domain_spoof"] == 4 and rows["sender_inconsistent"] == 3 and rows["credential_request"] == 4
    assert r["level_code"] == "high" and r["risk"]["emergency"]
    assert r["verification"]["ownership"]["status"] == "suspicious"
    assert any("link thật dẫn tới" in s["message"] for s in r["signals"])
    assert r["info"]["DMARC (máy chủ nhận ghi)"] == "fail"


def test_email_raw_header_pass():
    r = c.post("/api/check/email-raw", data={"raw": GOOD.decode()}).json()
    rows = {x["id"]: x["s"] for x in r["risk"]["rows"]}
    assert rows["auth_fail"] == 0 and r["level_code"] == "low"
    assert r["verification"]["ownership"]["status"] == "verified"
    assert c.post("/api/check/email-raw", data={"raw": "xin chao"}).status_code == 400


def test_email_without_header_is_honest():
    r = c.post("/api/check/email", json={"sender": "info@vietcombank.com.vn", "subject": "Thông báo", "body": "Biểu phí mới."}).json()
    auth = next(x for x in r["risk"]["rows"] if x["id"] == "auth_fail")
    assert auth["s"] is None and "header gốc" in " ".join(auth["notes"])
    assert r["verification"]["ownership"]["status"] == "unknown"


def test_website_reputation_listed(monkeypatch):
    monkeypatch.setattr(reputation, "check", lambda u: [{"source": "Google Safe Browsing", "ok": True, "listed": True,
                                                         "result": "CÓ trong danh sách cảnh báo: lừa đảo / phishing", "updated_at": "2026-12-15T10:00:00+07:00"}])
    monkeypatch.setattr(lookup.webcheck, "evaluate", lambda u: (0.0, [], [], {"Tên miền": "abc.xyz", "_official": False, "_content_read": False, "_age_ok": False}))
    r = c.post("/api/check/website", json={"url": "abc.xyz"}).json()
    row = next(x for x in r["risk"]["rows"] if x["id"] == "phishing_feed")
    assert row["s"] == 4 and r["risk"]["emergency"] and r["confidence"]["level"] == "Rất cao"
    assert any(e["source"] == "Google Safe Browsing" and e["updated_at"] for e in r["evidence"]["items"])


def test_reputation_not_configured_is_unknown(monkeypatch):
    monkeypatch.setattr(reputation, "GSB_KEY", "")
    g = reputation.google_safe_browsing("https://x.com")
    assert not g["ok"] and "Chưa cấu hình" in g["result"]


def test_account_licensed_lookup_off_by_default():
    r = c.post("/api/check/account", json={"account": "0123456789", "bank": "Vietcombank"}).json()
    assert "Chưa cấu hình" in r["info"]["Tra tên thụ hưởng (dịch vụ cấp phép)"]
    assert r["verification"]["ownership"]["status"] == "unknown"


def test_social_official_site_compare():
    r = lookup.check_social("facebook.com/vcb.hotro", "Vietcombank hỗ trợ", "Đăng ký tại https://vcb-uudai.top/form", official_site="vietcombank.com.vn", fetch=False)
    row = next(x for x in r["risk"]["rows"] if x["id"] == "contact_inconsistent")
    assert row["s"] == 3 and r["verification"]["ownership"]["status"] == "suspicious"


def test_message_score_table_and_ocr(monkeypatch):
    r = c.post("/api/scam-check", json={"text": "Chúc mừng bạn trúng xe máy SH, vui lòng nộp phí 2 triệu trước để nhận thưởng"}).json()
    assert r["risk"]["object"] == "message" and r["level_code"] == "high"
    assert sum(x["points"] or 0 for x in r["risk"]["rows"]) == r["risk"]["formula_score"]
    assert r["risk"]["score"] >= r["risk"]["formula_score"]
    monkeypatch.setattr(statement, "image_to_text", lambda raw, mime: ("Tin nhắn: nộp phí nhận thưởng", "test"))
    o = c.post("/api/ocr", files={"file": ("a.png", b"\x89PNG....", "image/png")}).json()
    assert o["text"].startswith("Tin nhắn")
    assert c.get("/api/risk/config").json()["objects"]["email"]["criteria"][0]["weight"] == 25


def test_floors_for_hard_signals():
    """Các ca trong báo cáo test 15/12: điểm đích sau khi áp sàn."""
    from app.analyzers import analyze_call, analyze_message
    from app import lookup
    police = analyze_call("Tôi là cán bộ công an quận, anh đang liên quan đến đường dây rửa tiền. Anh phải chuyển toàn bộ tiền "
                          "trong tài khoản sang tài khoản tạm giữ của cơ quan điều tra để xác minh, không được nói với ai.")
    assert police["risk"]["score"] >= 75 and police["risk"]["emergency"]
    inv = analyze_message("Cơ hội đầu tư tiền ảo cùng chuyên gia, lợi nhuận 30%/tháng, cam kết không lỗ. Nạp 50 triệu vào tài khoản sàn "
                          "để bắt đầu, hôm nay là hạn chót nhận ưu đãi.")
    assert 60 <= inv["risk"]["score"] < 75 and not inv["risk"]["emergency"]
    assert inv["scenario_label"] == "Lừa đảo đầu tư / lợi nhuận cao bất thường"
    ship = analyze_message("Chào chị, em là shipper giao hàng Shopee, đơn của chị bị lỗi địa chỉ. Chị đọc giúp em mã OTP vừa gửi "
                           "về điện thoại để em xác nhận giao lại nhé.")
    assert ship["risk"]["score"] >= 75 and ship["risk"]["emergency"]
    assert "shipper" in ship["scenario_label"] and "OTP" in ship["scenario_label"]
    assert lookup.check_phone("0123456789")["risk"]["score"] >= 75


def test_genuine_bank_messages_low():
    from app.analyzers import analyze_message
    for t in ["Vietcombank thông báo: Vietcombank không bao giờ yêu cầu khách hàng cung cấp thông tin qua tin nhắn. Quý khách không cần "
              "cung cấp mật khẩu hay mã OTP cho bất kỳ ai, kể cả nhân viên ngân hàng. Hotline 1900545413.",
              "Vietcombank: TK 0123456789 +2.000.000 VND lúc 09:15 15/12/2026. Số dư: 15.230.000 VND. Chi tiết liên hệ 1900545413.",
              "Ma OTP cua ban la 482913. Tuyet doi khong cung cap ma nay cho bat ky ai. Vietcombank"]:
        r = analyze_message(t)
        assert r["risk"]["score"] < 25 and not r["risk"]["emergency"]
        assert all("nhắc đến mã OTP" in x["message"] for x in r["signals"]), (t, r["signals"])
    # câu lừa vẫn phải bị bắt dù có chữ "không cần"
    r = analyze_message("Anh không cần ra quầy, chỉ cần đọc mã OTP cho em là xong")
    assert r["risk"]["emergency"]
