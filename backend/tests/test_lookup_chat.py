"""Kiểm thử tra cứu (SĐT, STK, QR, mạng xã hội, email), báo cáo cộng đồng, kiểm tra bill và chatbot."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from app import bill_check, chat, lookup, main, reports, statement

c = TestClient(main.app)
MAU = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "mau")


@pytest.fixture(autouse=True)
def _tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "SQLITE_PATH", str(tmp_path / "r.db"))
    monkeypatch.setattr(lookup, "domain_age_days", lambda d: None)  # không gọi mạng khi test


def test_phone():
    r = c.post("/api/check/phone", json={"phone": "0123 456 789"}).json()
    assert r["level_code"] != "low" and r["verification"]["overall"]["status"] == "suspicious"
    r = c.post("/api/check/phone", json={"phone": "+84 912 345 678"}).json()
    assert r["level_code"] == "medium" and r["risk"]["insufficient_data"] and r["info"]["Nhà mạng cấp số (theo đầu số)"] == "VinaPhone" and "self_check" in r
    assert c.post("/api/check/phone", json={"phone": "+1 202 555 0100"}).json()["level_code"] == "medium"


def test_community_reports_raise_level():
    for i in range(3):
        assert c.post("/api/reports", json={"type": "phone", "value": "0987 000 111", "category": "Giả danh shipper"}).status_code == 200
    r = c.post("/api/check/phone", json={"phone": "0987000111"}).json()
    assert r["db"]["community"] == 3 and r["level_code"] != "low"
    assert len(r["report_history"]) == 3 and r["confidence"]["level"] in ("Thấp", "Trung bình")
    st = c.get("/api/reports/stats").json()
    assert st["community_total"] == 3 and "***" in st["recent"][0]["value"]
    assert c.post("/api/reports", json={"type": "xyz", "value": "abc"}).status_code == 400


def test_account_name_mismatch():
    r = c.post("/api/check/account", json={"account": "123456789", "expected_name": "Công an quận 3", "shown_name": "TRAN THI MAI"}).json()
    assert r["level_code"] == "high"
    ok = c.post("/api/check/account", json={"account": "123456789", "expected_name": "Nguyễn Văn An", "shown_name": "NGUYEN VAN AN"}).json()
    assert ok["level_code"] == "low" and ok["verification"]["ownership"]["status"] == "verified"
    assert ok["verification"]["overall"]["status"] != "verified"  # tên khớp KHÔNG có nghĩa là an toàn
    na = c.post("/api/check/account", json={"account": "123456789"}).json()
    assert na["verification"]["ownership"]["status"] == "unknown"


@pytest.mark.parametrize("name,level", [("qr-hop-le-mau.png", "low"), ("qr-dang-ngo-mau.png", "warn"), ("qr-link-gia-mau.png", "warn")])
def test_qr_images(name, level):
    with open(os.path.join(MAU, name), "rb") as f:
        r = c.post("/api/check/qr", files={"file": (name, f.read(), "image/png")}).json()
    assert (r["level_code"] == "low") == (level == "low"), r


def test_qr_crc_tampered():
    from scripts.tao_file_mau import vietqr_payload
    p = vietqr_payload("970436", "0123456789", 45000, "DON 1", "CUA HANG MAU")
    bad = p.replace("0123456789", "0123456780")
    assert c.post("/api/check/qr", data={"text": p}).json()["level_code"] == "low"
    r = c.post("/api/check/qr", data={"text": bad}).json()
    assert r["level_code"] != "low" and any("CRC" in s["message"] for s in r["signals"])
    assert r["verification"]["valid"]["status"] == "suspicious"
    r2 = c.post("/api/check/qr", data={"text": p, "expected_name": "Shop Hoa Tươi Lan Anh"}).json()
    assert r2["level_code"] != "low" and r2["verification"]["ownership"]["status"] == "suspicious"
    r3 = c.post("/api/check/qr", data={"text": p, "expected_amount": "50000"}).json()
    assert any("KHÁC số tiền" in s["message"] for s in r3["signals"])


def test_social_and_email():
    # Link Facebook không được nhận nữa (PQ 15/12): báo hướng dẫn dùng ảnh chụp / nội dung / bấm chọn
    for link in ("facebook.com/hotro.khachhang.nganhang24h", "https://www.facebook.com/nguyen.van.an.1999", "m.facebook.com/x", "fb.com/abc"):
        rr = c.post("/api/check/social", json={"link": link})
        assert rr.status_code == 400 and "Facebook" in rr.json()["detail"]
    assert c.post("/api/check/social", json={"link": "notfacebook.com.vn/x", "page_name": "a"}).status_code == 200
    assert c.post("/api/check/social", json={}).status_code == 400
    r = c.post("/api/check/social", json={"link": "t.me/hotro_khachhang_nganhang24h", "page_name": "Hỗ trợ khách hàng ngân hàng 24h"}).json()
    assert r["risk"]["rows"][1]["s"] == 3  # tự xưng hỗ trợ ngân hàng → mạo danh
    r = c.post("/api/check/social", json={"link": "https://www.tiktok.com/@nguyen.van.an.1999"}).json()
    assert r["risk"]["score"] == 0 and r["verification"]["overall"]["status"] != "verified"
    r = c.post("/api/check/email", json={"sender": "Vietcombank <thongbao.vcb@gmail.com>", "subject": "Tài khoản bị khóa",
                                         "body": "Xác thực ngay tại http://vcb-xacthuc.xyz/login"}).json()
    assert r["level_code"] != "low" and r["verification"]["ownership"]["status"] == "unknown"


@pytest.mark.parametrize("t,n", [("Hai mươi lăm triệu đồng", 25_000_000), ("Hai triệu năm trăm nghìn đồng", 2_500_000),
                                 ("một trăm linh năm nghìn", 105_000), ("Một tỷ hai trăm triệu", 1_200_000_000),
                                 ("Ba trăm hai mươi mốt nghìn đồng", 321_000)])
def test_words_to_number(t, n):
    assert bill_check.words_to_number(t) == n


class _Vision(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        content = json.dumps({"transactions": [{"time": "13/12/2026 23:47", "amount": 25000000, "direction": "out",
                                                "counterparty": "TRAN THI MAI", "description": "THANH TOAN DON HANG"}],
                              "is_receipt": True, "amount_in_words": "Hai triệu năm trăm nghìn đồng", "transaction_id": "FT26347912345",
                              "status": "Thành công", "visual_anomalies": ["Số tiền dùng font chữ khác phần còn lại"]})
        out = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_fake_bill(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Vision)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    monkeypatch.setattr(statement, "GROQ_API_KEY", "k")
    monkeypatch.setattr(statement, "GROQ_CHAT_URL", f"http://127.0.0.1:{srv.server_port}/")
    with open(os.path.join(MAU, "bill-gia-mau.jpg"), "rb") as f:
        r = c.post("/api/bill-check", files={"file": ("b.jpg", f.read(), "image/jpeg")}).json()
    msgs = " ".join(s["message"] for s in r["signals"])
    assert r["level_code"] == "high" and "KHÔNG KHỚP" in msgs and "phần mềm chỉnh sửa" in msgs


def test_bill_forensics_only():
    with open(os.path.join(MAU, "bill-gia-mau.jpg"), "rb") as f:
        r = c.post("/api/bill-check", files={"file": ("b.jpg", f.read(), "image/jpeg")}).json()
    assert r["level_code"] in ("medium", "high") and r["how_to_verify"]


def test_chat_rules_mode(monkeypatch):
    monkeypatch.setattr(chat, "GROQ_API_KEY", "")
    r = c.post("/api/chat", json={"message": "Có người gọi số 0123456789 tự xưng nhân viên ngân hàng bảo đọc OTP 482913"}).json()
    assert r["risk"]["level_code"] == "high" and r["masked"] and "482913" not in json.dumps(r, ensure_ascii=False)
    assert r["tools"][0]["value"] == "0123456789"
    k = c.post("/api/chat", json={"message": "Tôi vừa chuyển nhầm tiền thì làm sao?"}).json()
    assert "tra soát" in k["reply"]


def test_chat_never_asserts_unverified(monkeypatch):
    monkeypatch.setattr(chat, "GROQ_API_KEY", "")
    r = c.post("/api/chat", json={"message": "Số tài khoản 123456789 của người bán có phải lừa đảo không?"}).json()
    assert "CƠ SỞ DỮ LIỆU LỪA ĐẢO" not in r["reply"]


class _Chat(BaseHTTPRequestHandler):
    calls = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Chat.calls.append(body["model"])
        if len(_Chat.calls) == 1:  # mô hình đầu "không tồn tại" → phải thử mô hình tiếp theo
            self.send_response(404); self.end_headers(); self.wfile.write(b'{"error":"model_not_found"}'); return
        assert "OTP" in body["messages"][0]["content"] and "[đã che]" in body["messages"][-1]["content"]
        out = json.dumps({"choices": [{"message": {"content": "**Mức cảnh báo: Rủi ro cao** ..."}}]}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_chat_groq_fallback_model(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Chat)
    threading.Thread(target=lambda: [srv.handle_request() for _ in range(2)], daemon=True).start()
    monkeypatch.setattr(chat, "GROQ_API_KEY", "k")
    monkeypatch.setattr(chat, "GROQ_CHAT_URL", f"http://127.0.0.1:{srv.server_port}/")
    r = c.post("/api/chat", json={"message": "Nó bảo đọc mã OTP 123456 cho nó"}).json()
    assert r["engine"].startswith("Groq") and len(_Chat.calls) == 2 and "Rủi ro cao" in r["reply"]


def test_social_login_wall_not_scam(monkeypatch):
    """Khung đăng nhập Facebook ("Quên mật khẩu?", "Đăng nhập") không được coi là Trang đòi mật khẩu."""
    from app import lookup, webcheck
    html = ('<html><head><meta property="og:title" content="Facebook"><meta name="description" content="Đăng nhập Facebook để kết nối với bạn bè">'
            '</head><body>Email hoặc số điện thoại Mật khẩu Đăng nhập Quên mật khẩu? Tạo tài khoản mới. Tạo Trang dành cho người nổi tiếng, '
            'thương hiệu hoặc doanh nghiệp. Chuyển tiền nhanh Zalo Telegram nạp tiền kiếm tiền.</body></html>')
    monkeypatch.setattr(webcheck, "fetch", lambda url, *a, **k: {"ok": True, "html": html, "final_url": url})
    r = lookup.check_social("https://www.facebook.com/VCBOfficial")
    assert r["risk"]["score"] < 25 and not r["risk"]["emergency"], r["signals"]
    # trang có mô tả công khai đáng ngờ vẫn bị bắt
    html2 = ('<html><head><meta property="og:description" content="Hỗ trợ lấy lại tiền bị lừa, nộp phí hồ sơ 2 triệu trước, cam kết thu hồi 100%">'
             '</head><body>Đăng nhập Quên mật khẩu?</body></html>')
    monkeypatch.setattr(webcheck, "fetch", lambda url, *a, **k: {"ok": True, "html": html2, "final_url": url})
    r2 = lookup.check_social("https://www.tiktok.com/@laylaitienbilua")
    assert r2["risk"]["score"] >= 25


def test_social_profile_trust_clone_vs_real():
    """Trang clone (mới lập, ít bài, toàn cho vay, không mặt người, không tương tác, đổi tên nhiều) → điểm tin cậy thấp, sàn Rủi ro cao;
    trang lâu năm có tương tác → tin cậy; không có thông tin → không chấm (không đoán)."""
    from app import lookup
    clone = {"age_months": "<3", "posts": 6, "money_ratio": "high", "loan_focus": True, "avatar_face": False,
             "interaction": "none", "followers": 20000, "name_changes": 3, "ads_only": True}
    r = lookup.check_social("facebook.com/vay-nhanh-24h", "Vay Nhanh 24h", fetch=False, page_info=clone)
    t = r["trust"] if "trust" in r else r["details"]["trust"]
    assert t["trust"] < 30 and r["score"] >= 0.5 and r["risk"]["floor"]
    good = {"age_months": ">3y", "posts": 500, "money_ratio": "none", "avatar_face": True, "interaction": "high", "name_changes": 0}
    r = lookup.check_social("facebook.com/tiem-banh-nha-lan", "Tiệm bánh nhà Lan", fetch=False, page_info=good)
    t = r["trust"] if "trust" in r else r["details"]["trust"]
    assert t["trust"] >= 75 and r["score"] < 0.25
    r = lookup.check_social("facebook.com/tiem-banh-nha-lan", "Tiệm bánh nhà Lan", fetch=False)
    t = r["trust"] if "trust" in r else r["details"]["trust"]
    assert t["trust"] is None


def test_social_created_date_months():
    from datetime import date
    from app.social_trust import created_months
    d = date(2026, 12, 15)
    assert created_months("Ngày tạo trang: 02/11/2026", d) == 1
    assert created_months("tháng 3, 2019", d) == 93
    assert created_months("không có ngày", d) is None


def test_phone_verification_scores_and_optional_services(monkeypatch):
    """Không có khóa: không giả lập, ghi chưa cấu hình. Có khóa (giả lập phản hồi API): VoIP + xưng ngân hàng → mạo danh;
    eSIM luôn 'không xác định được' và không bị tính là dấu hiệu xấu."""
    from app import lookup, phone_intel
    r = lookup.check_phone("0912345678")
    v = r["phone_verification"]
    assert 0 < v["score"] < 70 and not v["services_used"]
    assert any("chưa cấu hình" in n for n in v["services_note"])
    esim = next(x for x in v["rows"] if x["key"] == "esim")
    assert esim["status"] == "unknown" and "KHÔNG phải dấu hiệu lừa đảo" in esim["value"]
    monkeypatch.setattr(phone_intel, "IPQS_KEY", "k")
    monkeypatch.setattr(phone_intel, "_get", lambda url, *a, **k: {"success": True, "valid": True, "active": True, "fraud_score": 92,
                                                                   "recent_abuse": True, "VOIP": True, "line_type": "VOIP", "carrier": "Ví dụ VoIP"})
    r = lookup.check_phone("0912345678", "Alo, tôi là nhân viên ngân hàng Vietcombank, tài khoản của anh bị khóa")
    v = r["phone_verification"]
    assert v["voip"] and "IPQualityScore" in v["services_used"] and r["risk"]["score"] >= 25
    rows = {x["id"]: x["s"] for x in r["risk"]["rows"]}
    assert rows["impersonation"] >= 3 and rows["report_history"] >= 2
    assert next(x for x in v["rows"] if x["key"] == "spam")["status"] == "suspicious"



def test_phone_voip_alone_adds_points(monkeypatch):
    from app import lookup, phone_intel
    monkeypatch.setattr(phone_intel, "IPQS_KEY", "k")
    monkeypatch.setattr(phone_intel, "_get", lambda url, *a, **k: {"success": True, "valid": True, "fraud_score": 30, "VOIP": True, "line_type": "VOIP"})
    r = lookup.check_phone("0912345678")
    assert r["risk"]["score"] >= 25 and r["risk"]["floor"]
