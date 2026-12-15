"""Kiểm tra gói dữ liệu gửi lên Groq đúng định dạng (dùng máy chủ giả lập cục bộ, không gọi Groq thật)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from app import speech

received = {}


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        from email.parser import BytesParser
        from email.policy import default
        n = int(self.headers["Content-Length"])
        raw = self.rfile.read(n)
        msg = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw)
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            received[name] = part.get_content() if name != "file" else part.get_payload(decode=True)
        received["auth"] = self.headers["Authorization"]
        body = json.dumps({"text": " Alo em là nhân viên ngân hàng", "duration": 5.2,
                           "segments": [{"start": 0, "end": 5.2, "text": " Alo em là nhân viên ngân hàng"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_groq_request(tmp_path, monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    monkeypatch.setattr(speech, "GROQ_URL", f"http://127.0.0.1:{srv.server_port}/")
    monkeypatch.setattr(speech, "GROQ_API_KEY", "test-key")
    f = tmp_path / "goi.mp3"; f.write_bytes(b"ID3fakeaudio")
    r = speech.transcribe(str(f))
    assert r["text"] == "Alo em là nhân viên ngân hàng" and r["duration"] == 5.2 and r["segments"][0]["end"] == 5.2
    assert received["model"].strip() == "whisper-large-v3" and received["language"].strip() == "vi"
    assert received["response_format"].strip() == "verbose_json"
    assert received["file"] == b"ID3fakeaudio" and received["auth"] == "Bearer test-key"
