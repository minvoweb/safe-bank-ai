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
    ("otp", [r"\b(doc|cung cap|gui|dua|(?<!thong )bao|nhan|xin|cho xin|nhap) (lai |giup |cho |ngay |luon |nhanh )*(em |toi |minh |chung toi |ben em )?(cai )?(ma )?(otp|o te pe|\bo t p\b|ma xac (thuc|minh)|ma \d so|ma (gom )?(sau|bon|tam) (chu )?so)",
             r"doc (giup|cho|ngay|lai).{0,20}\bma\b", r"(otp|o te pe|ma xac (thuc|minh)|ma (sau|bon|\d) so) (vua )?(gui|ve|nhan).{0,30}(doc|cho em|cho toi|cho minh|bao)",
             r"ma gom \d", r"cho (em|toi|minh) (xin )?(cai )?ma"], 0.35,
     "Yêu cầu cung cấp/đọc mã OTP hoặc mã xác thực – ngân hàng KHÔNG BAO GIỜ yêu cầu điều này."),
    ("otp_mention", [r"\botp\b", r"o te pe", r"ma xac (thuc|minh)"], 0.05,
     "Có nhắc đến mã OTP / mã xác thực – không đọc mã này cho bất kỳ ai."),
    ("credentials", [r"mat khau", r"ten dang nhap", r"\bcvv\b", r"xe ve ve", r"so the", r"ngay het han", r"ma pin"], 0.3,
     "Đòi thông tin bảo mật (mật khẩu, số thẻ, CVV, mã PIN)."),
    ("urgent", [r"\bgap\b", r"khan cap", r"ngay lap tuc", r"trong (vong )?\d+ ?(phut|gio|h)\b", r"sau \d+ ?(gio|h)\b",
                r"chi con", r"ngay hom nay", r"khong kip", r"han chot", r"het han (trong|hom nay|ngay)"], 0.15,
     "Tạo áp lực thời gian, thúc giục hành động gấp."),
    ("threat", [r"bi khoa", r"phong toa", r"tam khoa", r"bi huy", r"cat dien", r"xu ly theo phap luat", r"toa an",
                r"bao cong an", r"bi phat", r"khoa 2 chieu"], 0.2,
     "Đe dọa khóa tài khoản / xử lý pháp luật để gây hoảng sợ."),
    ("prize", [r"trung thuong", r"nhan qua", r"hoan tien", r"tri an", r"qua tang", r"\btrung (giai|xe|mot|1|iphone|dien thoai|phan qua|voucher|sh|tien)",
               r"may man (trung|nhan|duoc)", r"vong quay (may man)?", r"rut thuong", r"nhan (giai|thuong|phan thuong)", r"giai (dac biet|nhat|nhi|ba)",
               r"phan qua", r"boc tham", r"(duoc )?(tang|tri an) (mien phi|1|mot)", r"chuong trinh (khuyen mai|tri an|uu dai|quay so)",
               r"qua (tu|gui tu|o) (my|uc|anh|phap|duc|nhat|han|nuoc ngoai|chau au)", r"(gui|tang) qua (ve|cho)", r"lai (suat )?0 ?%",
               r"khong can the chap"], 0.2,
     "Hứa hẹn phần thưởng, hoàn tiền hoặc lợi nhuận phi thực tế."),
    ("transfer", [r"chuyen (gap|ngay|truoc|toan bo|lai|tien vao|het)", r"tai khoan (tam giu|an toan|tam thoi)", r"nap \d",
                  r"phi (thue|bao hiem|giao lai)", r"chuyen nham", r"chuyen (\w+ ){0,4}(trieu|ty|nghin|ngan)\b",
                  r"chuyen (\w+ )?(vao|qua|sang|cho) (\w+ )?(tai khoan|so tai khoan|stk|so nay)", r"nap (them|tien|truoc|vao)",
                  r"chuyen (khoan|tien) (gap|ngay|giup|ho|truoc)", r"(gui|chuyen) (giup|ho) .{0,20}(tien|trieu)", r"toan bo (so du|tien)", r"chuyen .{0,40}(so tai khoan|stk) nay"], 0.3,
     "Yêu cầu chuyển tiền / nạp tiền / đóng phí trước."),
    ("authority", [r"cong an", r"vien kiem sat", r"co quan dieu tra", r"can bo dieu tra", r"cuc thue", r"toa an",
                   r"canh sat", r"bao hiem xa hoi", r"cuc vien thong", r"rua tien", r"vu an", r"duong day (ma tuy|rua tien)"], 0.25,
     "Giả danh cơ quan chức năng (công an, viện kiểm sát, thuế...)."),
    ("impersonate_bank", [r"nhan vien (ngan hang|" + "|".join(BANK_SHORT) + r")", r"(goi|ben) (tu )?(ngan hang|tong dai)",
                          r"(phong|bo phan) cham soc khach hang", r"bo phan the", r"(em|toi|minh) (la |o |ben )(ngan hang|" + "|".join(BANK_SHORT) + r")"], 0.1,
     "Tự xưng là nhân viên/tổng đài ngân hàng – cần xác minh qua số tổng đài chính thức."),
    ("remote_app", [r"cai (dat )?(giup |them )?(ung dung|app)", r"cai app", r"dieu khien (man hinh|dien thoai|tu xa)", r"cap quyen",
                    r"teamviewer", r"ultraviewer", r"anydesk", r"file apk", r"\.apk", r"tro nang", r"chia se man hinh",
                    r"tai (ve )?(ung dung|app) (theo|qua|tai) (duong )?link"], 0.35,
     "Yêu cầu cài ứng dụng lạ / cấp quyền điều khiển máy – nguy cơ bị chiếm quyền điện thoại."),
    ("secrecy", [r"khong (duoc )?noi (voi|cho) ai", r"giu bi mat", r"khong duoc cup may", r"dung goi lai",
                 r"khong chia se cuoc goi", r"dung (noi|ke|bao|cho) (voi |cho )?(ai|bo|me|ba|vo|chong|gia dinh|nguoi nha|nguoi than)",
                 r"khong (duoc )?(ke|bao) (voi|cho) (ai|gia dinh|nguoi than)", r"dung goi (dien )?(cho )?ai", r"dung cup may"], 0.3,
     "Yêu cầu giữ bí mật, không được cúp máy hoặc liên hệ người thân."),
    ("biometric", [r"sinh trac hoc", r"quay video khuon mat", r"anh (hai|2) mat (can cuoc|cccd)", r"\bvneid\b", r"dinh danh"], 0.15,
     "Lấy cớ cập nhật sinh trắc học/định danh để thu thập khuôn mặt, giấy tờ (có thể bị dùng cho Deepfake)."),
    ("investment", [r"loi nhuan", r"dau tu", r"x2 tai khoan", r"x2 von", r"san (giao dich|forex|coin)", r"\bforex\b",
                    r"tien ao", r"usdt", r"chuyen gia (tai chinh|dau tu)", r"nhom kin", r"bao lai", r"hoan von",
                    r"\d+ ?%/ ?(thang|tuan|ngay)", r"\d+ ?% (mot|moi|1) (thang|tuan|ngay)", r"cam ket (khong rui ro|khong lo|hoan von|loi nhuan)"], 0.15,
     "Lời mời đầu tư hứa hẹn lợi nhuận / sàn giao dịch không rõ nguồn gốc – dấu hiệu lừa đảo đầu tư."),
    ("job_scam", [r"viec nhe luong cao", r"lam tai nha", r"cong tac vien", r"chot don", r"nhiem vu", r"hoa hong"], 0.2,
     "Dấu hiệu lừa đảo tuyển dụng/làm nhiệm vụ nhận hoa hồng."),
    ("family_emergency", [r"tai nan", r"cap cuu", r"benh vien", r"vien phi", r"\bmo gap\b", r"phau thuat", r"ket (o|tai) san bay",
                          r"dang (bi )?(giu|bat)", r"tien (mo|vien phi|bao lanh)"], 0.2,
     "Tạo tình huống khẩn cấp (tai nạn, cấp cứu, viện phí) để xin tiền – thủ đoạn giả danh người thân, có thể dùng Deepfake/DeepVoice."),
    ("relative", [r"\b(me|bo|ba|chi|anh|em|con|ban|ong) oi\b.{0,100}(chuyen (gap|giup|ngay|cho (con|em|tao|minh|toi|ban))|gui (gap|giup)|cho (con|em|tao|minh) (vay|muon)|\bvay\b|\bmuon\b)", r"(cho|em|con|tao|minh|toi) (muon|vay) (tam )?\d+",
                  r"ket tien", r"chieu (tao|em|minh|con) tra", r"dang hop.{0,20}(khong|ko) nghe may"], 0.15,
     "Nhắn/gọi như người quen để vay tiền gấp – cần gọi lại số đã lưu để xác minh (tài khoản có thể bị chiếm)."),
    ("fee_first", [r"phi (ho so|van chuyen|ship|xac (thuc|minh)|rut (tien|von)|kich hoat|mo khoa|giai ngan|bao hiem khoan vay|dong bo|nhan (qua|thuong))",
                   r"(dong|nop) (them )?(phi|thue|tien phat)", r"(chuyen|nap|dat) coc", r"phi (dao tao|dong phuc)", r"tien boi tron",
                   r"phi (thu tuc|thong quan|hai quan|nhan giai|van chuyen|chuyen phat|xac nhan|bao hanh|giu cho|kich hoat|rut thuong)",
                   r"thue (thu nhap|tncn|qua tang|\d+ ?%|10|muoi phan tram)", r"(dong|nop|chuyen|thanh toan|tra) (truoc )?(tien )?(thue|le phi|phi)",
                   r"(dong|nop|chuyen|nap|thanh toan|tra|dat) (tien )?truoc", r"\bcoc (truoc|\d+ ?%)", r"tien coc", r"thanh toan phi"], 0.25,
     "Yêu cầu đóng phí / đặt cọc trước khi nhận tiền, quà, khoản vay hoặc rút tiền."),
    ("card_upgrade", [r"nang (cap )?han muc", r"nang cap (the|tai khoan|bao mat|sim)", r"chuan hoa (thong tin|thue bao)", r"khoa sim",
                      r"kich hoat (the|tai khoan|ung dung)", r"(du lieu|thong tin) .{0,20}chua dong bo", r"tich hop so do"], 0.2,
     "Lấy cớ nâng hạn mức, nâng cấp thẻ/SIM, đồng bộ dữ liệu – kịch bản thường dùng để lấy thông tin và OTP."),
    ("personal_id", [r"(chup|gui|cung cap|doc|dua|nhan) (\w+ ){0,4}(can cuoc|cccd|so dinh danh|chung minh nhan dan|cmnd)", r"quet khuon mat",
                     r"chup .{0,15}so do", r"quay video khuon mat"], 0.15,
     "Yêu cầu cung cấp/chụp CCCD, quét khuôn mặt – thông tin có thể bị dùng để mở tài khoản, vay tiền mạo danh."),
    ("suspicious_link", [r"bam (vao |vo )?(duong )?link", r"truy cap (vao )?(duong )?link", r"nhan (vao|vo) (duong )?link",
                         r"link (em|toi|minh|ben em|duoc) gui", r"(dang nhap|xac thuc|cap nhat) (vao|tai|theo|qua) (duong )?link",
                         r"quet ma qr", r"vao link"], 0.2,
     "Yêu cầu bấm đường link / quét mã QR do người lạ gửi – có thể dẫn tới website giả hoặc mã độc."),
    ("delivery_refund", [r"don hang.{0,30}(hoan|loi|that bai|sai dia chi|bi giu)", r"hoan tien (don|hoc phi|thue)", r"loi thanh toan",
                         r"giao hang (that bai|khong thanh cong)", r"cap nhat dia chi"], 0.15,
     "Giả danh shipper / sàn thương mại điện tử / đơn vị hoàn tiền."),
    ("org_impersonation", [r"dien luc", r"(cong ty )?(cap nuoc|nuoc sach)", r"no cuoc", r"cat (dien|nuoc|mang|dich vu|thue bao)",
                           r"phat nguoi", r"vi pham giao thong", r"(nha truong|giao vien chu nhiem)", r"nhan vien y te"], 0.15,
     "Giả danh điện lực, nhà mạng, CSGT (phạt nguội), nhà trường, y tế... để đòi tiền hoặc gửi link."),
    ("loan", [r"duoc duyet vay", r"giai ngan", r"mo goi vay", r"vay (von|tien|online) (lai suat|lai|uu dai|nhanh)", r"lai suat 0"], 0.15,
     "Chào mời vay vốn ưu đãi / được duyệt vay – kịch bản đòi phí hồ sơ trước khi giải ngân."),
    ("pay_to_receive", [r"(nop|dong|chuyen|nap|thanh toan|tra|(?<!soan )(?<!soan tin )\bgui(?! \[?(number|\d{3,5})\]?))\b.{0,50}\b(de|thi moi|roi moi|moi|truoc khi) (duoc )?(nhan|rut|giai ngan|kich hoat|mo khoa|lay) ",
                        r"(nop|dong|chuyen|nap|thanh toan|tra)\b.{0,50}\b(de|thi moi|roi moi|moi|truoc khi) (duoc )?(nhan|rut|giai ngan|kich hoat|mo khoa|lay)$",
                        r"(phi|thue|coc)\b.{0,30}\b(de|moi|thi moi) (duoc )?(nhan|rut|giai ngan|lay)",
                        r"(nhan|rut|linh) (thuong|giai|qua|tien|hang|khoan vay|tien goc|hoa hong)\b.{0,40}\b(nop|dong|phi|thue|nap|chuyen truoc|dat coc)",
                        r"(muon|de) (nhan|rut) .{0,30}(phai|can) (nop|dong|chuyen|nap|thanh toan)"], 0.3,
     "Bắt nộp tiền / phí / thuế TRƯỚC thì mới được nhận thưởng, quà, khoản vay hoặc rút tiền – dấu hiệu lừa đảo ứng trước phí."),
    ("shop_deposit", [r"(shop|ban hang|don hang|dat hang|mua hang|gui hang|san pham|hang gia re).{0,60}(coc truoc|tien coc|dat coc|chuyen khoan truoc|thanh toan truoc|chuyen truoc)",
                      r"(coc truoc|dat coc|chuyen khoan truoc|thanh toan truoc|chuyen truoc).{0,60}(moi gui hang|moi giao|gui hang|ship)"], 0.15,
     "Người bán bắt cọc / chuyển khoản trước khi giao hàng – nên chọn thanh toán khi nhận hàng hoặc qua sàn."),
    ("customs_gift", [r"hai quan", r"thong quan", r"kien hang (quoc te|nuoc ngoai)", r"(buu kien|kien hang|qua) .{0,20}bi (giu|tam giu)",
                      r"(nguoi yeu|ban) (nuoc ngoai|quen qua mang)", r"(vang|do la|usd|trang suc) .{0,20}(trong|kem) (qua|kien hang)"], 0.2,
     "Quà/kiện hàng từ nước ngoài bị “hải quan giữ” – kịch bản lừa tình cảm, đòi phí thông quan."),
    ("extortion", [r"phat tan (anh|video|clip|hinh)", r"anh (nhay cam|nong|khoa than)", r"video (nhay cam|nong)", r"tong tien",
                   r"gui (cho )?(nguoi than|gia dinh|co quan|noi lam viec|ban be)", r"(mua|giu) im lang", r"ghep mat"], 0.3,
     "Đe dọa phát tán ảnh/video (có thể ghép bằng AI/deepfake) để tống tiền – không trả tiền, lưu bằng chứng, báo công an."),
    ("account_rental", [r"(cho )?thue (tai khoan|stk|sim)", r"muon (tai khoan|stk|sim)", r"dung ten (sim|tai khoan)",
                        r"(nhan|chuyen) ho tien.{0,30}hoa hong", r"(mo|lam) (tai khoan|the) (giup|ho)", r"ban tai khoan ngan hang"], 0.3,
     "Đề nghị thuê/mượn tài khoản ngân hàng, SIM hoặc nhận hộ tiền – có thể bị dùng để rửa tiền, người cho thuê cũng liên đới."),
    ("recovery_scam", [r"lay lai tien (bi lua|da mat)", r"thu hoi (tien|tai san) (bi lua|bi mat)", r"(luat su|hacker|cong an).{0,30}(lay lai|thu hoi)",
                       r"cam ket (lay lai|thu hoi) \d+ ?%"], 0.3,
     "“Dịch vụ lấy lại tiền bị lừa” – thủ đoạn lừa đảo lần hai, thường đòi phí hoặc OTP."),
    ("contact_offplatform", [r"\bzalo\b", r"telegram", r"lien he (ngay )?(so )?0[35789]\d{8}\b",
                            r"(?<!tk )(?<!stk )(?<!khoan )(?<!so tai khoan )\b0[35789]\d{8}\b"], 0.1,  # số di động, không phải số TK
     "Dẫn dụ liên hệ qua Zalo/Telegram/số điện thoại cá nhân thay vì kênh chính thức."),
]

SAFE_RULES = [
    ("safe_warning", [r"khong (bao gio )?(yeu cau|cung cap).{0,40}(otp|mat khau)", r"tuyet doi khong cung cap",
                      r"khong chia se ma", r"khong can (anh|chi|ban)? ?cung cap"], -0.25,
     "Có lời nhắc bảo mật chuẩn của ngân hàng (không chia sẻ OTP)."),
    ("official_channel", [r"ung dung chinh thuc", r"quay giao dich", r"chi nhanh", r"tong dai (chinh thuc|in (sau|tren) the)",
                          r"(tai|toi|den|ra) quay", r"website chinh thuc"], -0.15,
     "Hướng dẫn đến kênh chính thức (ứng dụng, quầy, tổng đài in trên thẻ)."),
]


# Câu phủ định kiểu "ngân hàng KHÔNG BAO GIỜ yêu cầu cung cấp OTP" là lời nhắc an toàn, không phải dấu hiệu lừa đảo.
# Câu PHỦ ĐỊNH của ngân hàng thật ("không bao giờ yêu cầu", "không cần cung cấp mật khẩu hay mã OTP") không phải là đòi OTP.
# Phần bị xóa dừng lại ở các từ chuyển ý ("chỉ cần", "nhưng", "vui lòng"...) để câu lừa kiểu
# "không cần ra quầy, chỉ cần đọc mã OTP" vẫn bị bắt.
_NEG_SPAN = r"(?:(?!\b(?:chi can|chi viec|nhung|vui long|hay doc|hay gui|hay nhap|hay cung cap|roi doc|sau do|thi)\b)[^.!?\n]){0,60}"
NEGATION_RE = re.compile(r"\b(khong ((bao gio|he|duoc|can|nen|phai|bao gio can|bao gio duoc|duoc phep) )?|(?<!ung )(?<!su )(?<!tin )dung (bao gio |nen )?"
                         r"|tuyet doi khong (duoc |nen )?|chang bao gio |khong ai duoc |ko (can |duoc )?|(se mat tien|bi mat tien|bi lua)[^.!?\n]{0,30}neu (quy khach |ban )?|canh bao:? )"
                         r"(yeu cau|cung cap|hoi|xin|chia se|tiet lo|doc|gui|bam|cai|nhan vao|truy cap|chuyen|nhap|dua)" + _NEG_SPAN +
                         r"|\b(khong|ko|chang) (phai |can |he )?(thu|nop|dong|thanh toan|tra|mat|ton)( them)?( bat ky| bat cu)?( (khoan|dong|chi))? (phi|tien|le phi|thue|dong nao)[^.!?\n]{0,20}")


def neutralize_negations(t: str) -> str:
    return NEGATION_RE.sub(" ", t)


def match_text_rules(text: str, rules=TEXT_RULES):
    t = normalize_text(text)
    if rules is TEXT_RULES:
        t = neutralize_negations(t)
    hits = []
    for code, patterns, weight, desc in rules:
        for p in patterns:
            m = re.search(p, t)
            if m:
                hits.append({"code": code, "weight": weight, "message": desc, "evidence": m.group(0)})
                break
    if any(h["code"] == "otp" for h in hits):
        hits = [h for h in hits if h["code"] != "otp_mention"]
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
        int(u.startswith("https://") or "://" not in u),  # tin nhắn thường ghi tên miền không kèm http(s): không coi là "không HTTPS"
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
