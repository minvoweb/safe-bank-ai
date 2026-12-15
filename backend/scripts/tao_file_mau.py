"""Tạo các file mẫu (sao kê CSV/Excel/PDF, ảnh chụp giao dịch, ảnh AI) để demo.
Chạy: python scripts/tao_file_mau.py  (trong thư mục backend). File được ghi vào frontend/public/mau/.
Toàn bộ là dữ liệu GIẢ LẬP."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "mau")
os.makedirs(OUT, exist_ok=True)
FONT = next((p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"] if os.path.exists(p)), None)
FONT_B = next((p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"] if os.path.exists(p)), FONT)
random.seed(3)


def transactions():
    t0 = datetime(2026, 11, 15, 8, 0)
    rows, bal = [], 38_500_000
    regular = [("Highlands Coffee", 55_000, 59_000), ("GRAB", 35_000, 90_000), ("SHOPEE PAY", 120_000, 450_000),
               ("Com trua van phong", 35_000, 50_000), ("NGUYEN THI HOA 0071000123456 tien nha", 3_500_000, 3_500_000),
               ("TRAN VAN NAM 0451000987654 tra tien an", 150_000, 300_000), ("Thanh toan hoa don dien EVN", 450_000, 650_000)]
    day = t0
    for d in range(28):
        day = t0 + timedelta(days=d)
        for _ in range(random.randint(1, 2)):
            name, lo, hi = random.choice(regular[:4] + regular[5:6])
            if "tien nha" in name:
                continue
            amt = round(random.randint(lo, hi), -3)
            when = day.replace(hour=random.randint(7, 21), minute=random.randint(0, 59))
            bal -= amt
            rows.append((when, amt, None, bal, f"{name} {when:%d%m}"))
        if d == 0:
            bal += 18_000_000
            rows.append((day.replace(hour=9, minute=5), None, 18_000_000, bal, "CONG TY ABC tra luong thang 11"))
        if d == 2:
            bal -= 3_500_000
            rows.append((day.replace(hour=19, minute=30), 3_500_000, None, bal, "Chuyen tien den NGUYEN THI HOA 0071000123456 tien nha thang 12"))
        if d == 10:
            bal -= 650_000
            rows.append((day.replace(hour=20, minute=12), 650_000, None, bal, "Thanh toan hoa don dien EVN"))
    # Kịch bản lừa đảo: bị gọi điện giả danh công an, chuyển tiền đêm khuya vào tài khoản lạ
    scam_day = t0 + timedelta(days=28)
    for h, m, amt, note in [(23, 12, 2_000_000, "NOP PHI XAC MINH HO SO 0001112223334"),
                            (23, 31, 15_000_000, "CHUYEN TIEN VAO TAI KHOAN TAM GIU 0001112223334 THEO YC CO QUAN DIEU TRA"),
                            (23, 48, 12_000_000, "CHUYEN TIEN VAO TAI KHOAN AN TOAN 0009998887776 GAP")]:
        bal -= amt
        rows.append((scam_day.replace(hour=h, minute=m), amt, None, bal, note))
    return rows


def make_tables(rows):
    df = pd.DataFrame([{"Ngày giao dịch": w.strftime("%d/%m/%Y %H:%M:%S"), "Số tham chiếu": f"FT{26000000 + i}",
                        "Ghi nợ": f"{d:,.0f}" if d else "", "Ghi có": f"{c:,.0f}" if c else "", "Số dư": f"{b:,.0f}",
                        "Diễn giải": n} for i, (w, d, c, b, n) in enumerate(rows)])
    head = ["NGÂN HÀNG MẪU (DỮ LIỆU GIẢ LẬP)", "SAO KÊ TÀI KHOẢN", "Chủ tài khoản: NGUYEN VAN A – STK: 0123456789",
            "Từ ngày 15/11/2026 đến ngày 13/12/2026", ""]
    with open(os.path.join(OUT, "sao-ke-mau.csv"), "w", encoding="utf-8-sig", newline="") as f:
        for h in head:
            f.write(h + "\n")
        df.to_csv(f, index=False)
    with pd.ExcelWriter(os.path.join(OUT, "sao-ke-mau.xlsx")) as xw:
        pd.DataFrame([[h] for h in head]).to_excel(xw, index=False, header=False, startrow=0)
        df.to_excel(xw, index=False, startrow=len(head))
    return df, head


def make_pdf(df, head):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    from reportlab.lib.styles import ParagraphStyle
    pdfmetrics.registerFont(TTFont("VN", FONT))
    pdfmetrics.registerFont(TTFont("VNB", FONT_B))
    doc = SimpleDocTemplate(os.path.join(OUT, "sao-ke-mau.pdf"), pagesize=landscape(A4), leftMargin=24, rightMargin=24)
    st = ParagraphStyle("t", fontName="VN", fontSize=7.5, leading=9)
    story = [Paragraph(h, ParagraphStyle("h", fontName="VNB", fontSize=12 if i < 2 else 9, leading=15)) for i, h in enumerate(head) if h]
    data = [list(df.columns)] + [[Paragraph(str(x), st) for x in r] for r in df.values.tolist()]
    t = Table(data, colWidths=[95, 70, 80, 80, 85, 360], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "VNB", 8), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b1b3f")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey)]))
    story.append(t)
    doc.build(story)


def make_screenshot(fake=False):
    """fake=True: bill giả – sửa số tiền bằng phần mềm chỉnh ảnh (khác font, lệch màu nền, chữ không khớp số)."""
    W, H = 720, 1280
    img = Image.new("RGB", (W, H), "#f3f6fb")
    d = ImageDraw.Draw(img)
    f = lambda s, b=False: ImageFont.truetype(FONT_B if b else FONT, s)
    d.rectangle([0, 0, W, 300], fill="#0e7a4f")
    d.text((W // 2, 70), "NGÂN HÀNG MẪU", font=f(30, True), fill="white", anchor="mm")
    d.ellipse([W // 2 - 50, 110, W // 2 + 50, 210], fill="white")
    d.text((W // 2, 160), "✓", font=f(60, True), fill="#0e7a4f", anchor="mm")
    d.text((W // 2, 255), "Chuyển tiền thành công", font=f(32, True), fill="white", anchor="mm")
    d.rounded_rectangle([40, 330, W - 40, 1180], radius=24, fill="white")
    d.text((W // 2, 400), "-2.500.000 VND" if fake else "-25.000.000 VND", font=f(48, True), fill="#c0392b", anchor="mm")
    d.text((W // 2, 450), "Hai triệu năm trăm nghìn đồng" if fake else "Hai mươi lăm triệu đồng", font=f(22), fill="#6b7280", anchor="mm")
    items = [("Thời gian", "13/12/2026 23:47:15"), ("Người nhận", "TRAN THI MAI"), ("Tài khoản nhận", "0009998887776"),
             ("Nội dung", "CHUYEN TIEN VAO TAI KHOAN AN TOAN GAP" if not fake else "THANH TOAN DON HANG 0912"),
             ("Trạng thái", "Thành công"), ("Mã giao dịch", "FT26347912345")]
    y = 490
    for k, v in items:
        d.text((80, y), k, font=f(24), fill="#6b7280")
        d.text((80, y + 36), v, font=f(27, True), fill="#111827")
        d.line([80, y + 92, W - 80, y + 92], fill="#e5e7eb", width=2)
        y += 100
    d.text((W // 2, 1230), "ẢNH MẪU – DỮ LIỆU GIẢ LẬP", font=f(20), fill="#9ca3af", anchor="mm")
    if not fake:
        img.save(os.path.join(OUT, "anh-giao-dich-mau.png"))
        return
    # Kẻ gian dán đè số tiền mới bằng font khác, nền hơi lệch màu
    alt = next((p for p in ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "C:/Windows/Fonts/timesbd.ttf"] if os.path.exists(p)), FONT_B)
    d.rectangle([150, 370, W - 150, 430], fill="#fbfbf9")
    d.text((W // 2, 400), "-25.000.000 VND", font=ImageFont.truetype(alt, 46), fill="#c43c2e", anchor="mm")
    exif = Image.Exif()
    exif[0x0131] = "Adobe Photoshop 25.0 (Windows)"
    img.save(os.path.join(OUT, "bill-gia-mau.jpg"), "JPEG", quality=88, exif=exif)


def make_ai_image():
    """Ảnh minh họa có gắn thông số sinh ảnh kiểu Stable Diffusion (để demo phát hiện qua metadata)."""
    n = 1024
    yy, xx = np.mgrid[0:n, 0:n] / n
    sky = np.stack([90 + 120 * yy, 140 + 80 * yy, 230 - 40 * yy], -1)
    hill = (yy > 0.62 + 0.08 * np.sin(xx * 9)).astype(float)[..., None]
    img = sky * (1 - hill) + hill * np.stack([40 + 50 * yy, 120 + 40 * yy, 60 + 20 * yy], -1)
    sun = ((xx - 0.72) ** 2 + (yy - 0.25) ** 2 < 0.006)[..., None]
    img = np.where(sun, [255, 220, 120], img)
    meta = PngInfo()
    meta.add_text("parameters", "a peaceful landscape with green hills and a bright sun, highly detailed\n"
                  "Negative prompt: blurry\nSteps: 30, Sampler: DPM++ 2M Karras, CFG scale: 7, Seed: 123456789, "
                  "Size: 1024x1024, Model: sd_xl_base_1.0")
    Image.fromarray(img.astype(np.uint8)).save(os.path.join(OUT, "anh-ai-mau.png"), pnginfo=meta)


def _tlv(tag, val):
    return f"{tag}{len(val):02d}{val}"


def vietqr_payload(bin_, account, amount=None, note="", name=""):
    from app.lookup import crc16_ccitt
    acct = _tlv("00", "A000000727") + _tlv("01", _tlv("00", bin_) + _tlv("01", account)) + _tlv("02", "QRIBFTTA")
    p = _tlv("00", "01") + _tlv("01", "12" if amount else "11") + _tlv("38", acct) + _tlv("53", "704")
    if amount:
        p += _tlv("54", str(amount))
    p += _tlv("58", "VN")
    if name:
        p += _tlv("59", name)
    if note:
        p += _tlv("62", _tlv("08", note))
    p += "6304"
    return p + crc16_ccitt(p)


def make_qr():
    import qrcode
    qrcode.make(vietqr_payload("970436", "0123456789", 45000, "THANH TOAN DON 1024", "CUA HANG MAU")).save(os.path.join(OUT, "qr-hop-le-mau.png"))
    qrcode.make(vietqr_payload("970422", "0001112223334", 25000000, "NOP PHI XAC MINH HO SO GAP")).save(os.path.join(OUT, "qr-dang-ngo-mau.png"))
    qrcode.make("http://vcb-xacthuc.xyz/login?ref=qr").save(os.path.join(OUT, "qr-link-gia-mau.png"))


if __name__ == "__main__":
    rows = transactions()
    df, head = make_tables(rows)
    make_pdf(df, head)
    make_screenshot()
    make_screenshot(fake=True)
    make_ai_image()
    make_qr()
    print("Đã tạo file mẫu trong", os.path.abspath(OUT), "-", len(rows), "giao dịch")
