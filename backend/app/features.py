"""
Trích xuất đặc trưng + luật giải thích (explainable rules) dùng chung cho
mô hình và cho phần "giải thích dấu hiệu đáng ngờ".
"""
from __future__ import annotations

import ipaddress
import re
import unicodedata
from urllib.parse import urlparse

from .data_gen import BAD_TLDS, BANK_SHORT, LEGIT_DOMAINS, SHORTENERS

URL_RE = re.compile(r"(https?://[^\s,;]+|www\.[^\s,;]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|vn|net|xyz|top|club|online|site|info|vip|icu|cc|live|ly|at|gy)(?:/[^\s]*)?)", re.I)


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalize_text(s: str) -> str:
    """Chuẩn hóa: chữ thường + bỏ dấu để bắt được cả tin nhắn viết không dấu."""
    return strip_accents(s.lower())


def extract_urls(text: str) -> list[str]:
    return [u.rstrip(".)") for u in URL_RE.findall(text or "")]


# ---------------------------------------------------------------------------
# Luật nhận diện dấu hiệu trong văn bản (tin nhắn / cuộc gọi)
# Mỗi luật: (mã, danh sách mẫu không dấu, trọng số, mô tả cho người dùng)
# ---------------------------------------------------------------------------
TEXT_RULES = [
    ("otp", [r"\botp\b", r"ma xac (thuc|minh)", r"ma gom \d", r"doc (giup|cho).{0,20}ma", r"ma \d so"], 0.35,
     "Yêu cầu cung cấp/đọc mã OTP hoặc mã xác thực – ngân hàng KHÔNG BAO GIỜ yêu cầu điều này."),
    ("credentials", [r"mat khau", r"ten dang nhap", r"\bcvv\b", r"so the", r"ngay het han", r"ma pin"], 0.3,
     "Đòi thông tin bảo mật (mật khẩu, số thẻ, CVV, mã PIN)."),
    ("urgent", [r"\bgap\b", r"khan cap", r"ngay lap tuc", r"trong (vong )?\d+ ?(phut|gio|h)\b", r"sau \d+ ?(gio|h)\b",
                r"chi con", r"ngay hom nay", r"khong kip"], 0.15,
     "Tạo áp lực thời gian, thúc giục hành động gấp."),
    ("threat", [r"bi khoa", r"phong toa", r"tam khoa", r"bi huy", r"cat dien", r"xu ly theo phap luat", r"toa an",
                r"bao cong an", r"bi phat", r"khoa 2 chieu"], 0.2,
     "Đe dọa khóa tài khoản / xử lý pháp luật để gây hoảng sợ."),
    ("prize", [r"trung thuong", r"nhan qua", r"hoan tien", r"tri an", r"qua tang", r"lai (suat )?0 ?%",
               r"khong can the chap", r"\d+ ?%/ ?(thang|tuan|ngay)", r"cam ket (khong rui ro|hoan von|loi nhuan)"], 0.2,
     "Hứa hẹn phần thưởng, hoàn tiền hoặc lợi nhuận phi thực tế."),
    ("transfer", [r"chuyen (gap|ngay|truoc|toan bo|lai|tien vao)", r"tai khoan (tam giu|an toan)", r"nap \d",
                  r"phi (thue|bao hiem|giao lai)", r"chuyen nham"], 0.3,
     "Yêu cầu chuyển tiền / nạp tiền / đóng phí trước."),
    ("authority", [r"cong an", r"vien kiem sat", r"co quan dieu tra", r"can bo dieu tra", r"cuc thue",
                   r"bao hiem xa hoi", r"cuc vien thong", r"rua tien"], 0.25,
     "Giả danh cơ quan chức năng (công an, viện kiểm sát, thuế...)."),
    ("impersonate_bank", [r"nhan vien (ngan hang|" + "|".join(BANK_SHORT) + r")", r"(goi|ben) (tu )?(ngan hang|tong dai)",
                          r"phong cham soc khach hang", r"bo phan the"], 0.1,
     "Tự xưng là nhân viên/tổng đài ngân hàng – cần xác minh qua số tổng đài chính thức."),
    ("remote_app", [r"cai (dat )?ung dung", r"cai app", r"dieu khien man hinh", r"cap quyen", r"teamviewer",
                    r"ultraviewer", r"anydesk", r"file apk", r"\.apk"], 0.35,
     "Yêu cầu cài ứng dụng lạ / cấp quyền điều khiển máy – nguy cơ bị chiếm quyền điện thoại."),
    ("secrecy", [r"khong (duoc )?noi (voi|cho) ai", r"giu bi mat", r"khong duoc cup may", r"dung goi lai",
                 r"khong chia se cuoc goi"], 0.3,
     "Yêu cầu giữ bí mật, không được cúp máy hoặc liên hệ người thân."),
    ("biometric", [r"sinh trac hoc", r"quay video khuon mat", r"anh (hai|2) mat (can cuoc|cccd)", r"\bvneid\b", r"dinh danh"], 0.15,
     "Lấy cớ cập nhật sinh trắc học/định danh để thu thập khuôn mặt, giấy tờ (có thể bị dùng cho Deepfake)."),
    ("investment", [r"loi nhuan", r"dau tu", r"x2 tai khoan", r"x2 von", r"san (giao dich|forex|coin)", r"\bforex\b",
                    r"tien ao", r"usdt", r"chuyen gia (tai chinh|dau tu)", r"nhom kin", r"bao lai", r"hoan von"], 0.15,
     "Lời mời đầu tư hứa hẹn lợi nhuận / sàn giao dịch không rõ nguồn gốc – dấu hiệu lừa đảo đầu tư."),
    ("job_scam", [r"viec nhe luong cao", r"lam tai nha", r"cong tac vien", r"chot don", r"nhiem vu", r"hoa hong"], 0.2,
     "Dấu hiệu lừa đảo tuyển dụng/làm nhiệm vụ nhận hoa hồng."),
    ("contact_offplatform", [r"\bzalo\b", r"telegram", r"lien he (ngay )?(so )?0\d{8,}", r"\b0\d{9}\b"], 0.1,
     "Dẫn dụ liên hệ qua Zalo/Telegram/số điện thoại cá nhân thay vì kênh chính thức."),
]

SAFE_RULES = [
    ("safe_warning", [r"khong (bao gio )?(yeu cau|cung cap).{0,40}(otp|mat khau)", r"tuyet doi khong cung cap",
                      r"khong chia se ma", r"khong can (anh|chi|ban)? ?cung cap"], -0.25,
     "Có lời nhắc bảo mật chuẩn của ngân hàng (không chia sẻ OTP)."),
    ("official_channel", [r"ung dung chinh thuc", r"quay giao dich", r"chi nhanh", r"tong dai (chinh thuc|in (sau|tren) the)"], -0.15,
     "Hướng dẫn đến kênh chính thức (ứng dụng, quầy, tổng đài in trên thẻ)."),
]


def match_text_rules(text: str, rules=TEXT_RULES):
    t = normalize_text(text)
    hits = []
    for code, patterns, weight, desc in rules:
        for p in patterns:
            m = re.search(p, t)
            if m:
                hits.append({"code": code, "weight": weight, "message": desc, "evidence": m.group(0)})
                break
    return hits


# ---------------------------------------------------------------------------
# Đặc trưng URL
# ---------------------------------------------------------------------------
LOOKALIKES = ["vietcornbank", "vietconbank", "techcombnk", "agribankk", "bidv-vn", "mbbank-vn",
              "vcb-", "vietcombank-", "-xacthuc", "capnhat", "nhanqua", "dinh-danh", "dang-nhap", "verify", "login", "otp"]


def _host(url: str) -> str:
    u = url if url.startswith("http") else "http://" + url
    try:
        return (urlparse(u).hostname or "").lower()
    except ValueError:
        return ""


def is_official_domain(host: str) -> bool:
    return any(host == d or host.endswith("." + d) for d in LEGIT_DOMAINS) or host.endswith(".gov.vn")


def url_features(url: str) -> list[float]:
    u = url.lower()
    host = _host(u)
    try:
        ipaddress.ip_address(host)
        is_ip = 1
    except ValueError:
        is_ip = 0
    return [
        len(u),
        u.count("-"),
        u.count("."),
        sum(ch.isdigit() for ch in host),
        int(u.startswith("https://")),
        is_ip,
        int(any(host.endswith(t) for t in BAD_TLDS)),
        int(any(s in host for s in SHORTENERS)),
        int(any(k in u for k in LOOKALIKES)),
        int(is_official_domain(host)),
        int("@" in u),
        int(bool(re.search(r"(com|vn)\.vn-|\.vn\.com|com\.vn-", host))),
    ]


URL_FEATURE_NAMES = ["do_dai", "so_gach_ngang", "so_dau_cham", "so_chu_so_ten_mien", "https", "la_dia_chi_ip",
                     "duoi_ten_mien_dang_ngo", "link_rut_gon", "tu_khoa_gia_mao", "ten_mien_chinh_thuc", "ky_tu_at",
                     "ten_mien_long_ghep"]


def explain_url(url: str):
    f = dict(zip(URL_FEATURE_NAMES, url_features(url)))
    host = _host(url)
    reasons = []
    if f["la_dia_chi_ip"]:
        reasons.append("Đường link dùng địa chỉ IP thay vì tên miền – thường gặp ở trang giả mạo.")
    if f["duoi_ten_mien_dang_ngo"]:
        reasons.append(f"Tên miền '{host}' có đuôi giá rẻ hay bị lạm dụng (.xyz, .top, .vip...).")
    if f["link_rut_gon"]:
        reasons.append("Link rút gọn che giấu địa chỉ thật của trang web.")
    if f["tu_khoa_gia_mao"]:
        reasons.append("Địa chỉ chứa từ khóa giả mạo/nhái tên ngân hàng (login, xacthuc, otp, nhanqua...).")
    if f["ten_mien_long_ghep"]:
        reasons.append("Tên miền lồng ghép kiểu 'bank.com.vn-xxx' để đánh lừa mắt người dùng.")
    if not f["https"] and not f["ten_mien_chinh_thuc"]:
        reasons.append("Không dùng kết nối bảo mật HTTPS.")
    if f["ky_tu_at"]:
        reasons.append("Chứa ký tự '@' có thể chuyển hướng sang trang khác.")
    safe = []
    if f["ten_mien_chinh_thuc"]:
        safe.append(f"Tên miền '{host}' nằm trong danh sách tên miền chính thức đã biết.")
    return reasons, safe
