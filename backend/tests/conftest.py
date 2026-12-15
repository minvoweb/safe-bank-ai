import os

# Bộ kiểm thử gọi API liên tục từ cùng một "IP" → tắt giới hạn lượt gọi (có test riêng cho giới hạn).
os.environ.setdefault("RATE_LIMIT_OFF", "1")
