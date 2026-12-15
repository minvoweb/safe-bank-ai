from fastapi.testclient import TestClient

from app import main, net
from app.main import app

c = TestClient(app)


def test_rate_check_window():
    ip = "203.0.113.9"
    assert all(main.rate_check(ip, "t", 3, now=1000 + i) for i in range(3))
    assert not main.rate_check(ip, "t", 3, now=1004)
    assert main.rate_check(ip, "t", 3, now=1000 + main.RATE_WINDOW + 5)  # hết cửa sổ thì được gọi lại


def test_rate_limit_returns_429(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_OFF", "0")
    monkeypatch.setattr(main, "HEAVY_LIMIT", 2)
    main._hits.clear()
    h = {"X-Forwarded-For": "198.51.100.7"}
    codes = [c.post("/api/chat", json={"message": "xin chào"}, headers=h).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429
    main._hits.clear()


def test_groq_quota(monkeypatch):
    monkeypatch.setattr(net, "GROQ_MAX_PER_HOUR", 1)
    net._groq_calls.clear()
    net.groq_take()
    try:
        net.groq_take()
        raise AssertionError("phải chặn")
    except net.QuotaExceeded:
        pass
    net._groq_calls.clear()


def test_stats_has_no_user_text():
    c.post("/api/scam-check", json={"text": "Ma OTP cua ban la 123456"})
    d = c.get("/api/stats").json()
    assert "recent" not in d and "123456" not in str(d)
