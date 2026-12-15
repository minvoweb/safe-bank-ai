"""
Kiểm tra ảnh có dấu hiệu do AI tạo ra / chỉnh sửa (Deepfake) hay không.

Kết hợp 3 lớp phân tích (đều miễn phí, chạy trên máy):

1. Siêu dữ liệu (metadata): tìm "dấu vân tay" mà công cụ AI để lại trong file
   - Chứng chỉ nguồn gốc C2PA / IPTC "trainedAlgorithmicMedia" (OpenAI, Google, Adobe, Microsoft... gắn vào ảnh AI)
   - Thông số sinh ảnh của Stable Diffusion (AUTOMATIC1111 "parameters", ComfyUI "prompt/workflow")
   - Tên phần mềm AI trong EXIF/XMP (Midjourney, DALL·E, Firefly, Imagen, Gemini, Flux...)
   - Thông tin máy ảnh thật (hãng, đời máy, thông số chụp) → dấu hiệu ảnh chụp thật
2. Dấu vết điểm ảnh (forensics): độ nhiễu cảm biến, phổ tần số (Fourier), kích thước ảnh,
   ELA (Error Level Analysis) để làm lộ vùng bị chỉnh sửa/ghép.
3. Mô hình học sâu (tùy chọn): nếu đã cài `transformers` + `torch` (requirements-ai.txt), dùng
   mô hình phân loại ảnh AI mã nguồn mở (mặc định Organika/sdxl-detector, đổi bằng biến AI_IMAGE_MODEL).

GIỚI HẠN: Không công cụ nào phát hiện ảnh AI chính xác 100%. Ảnh qua Zalo/Facebook bị nén và mất
metadata; ảnh từ công cụ AI mới có thể qua mặt mô hình. Kết quả chỉ mang tính tham khảo.
"""
from __future__ import annotations

import base64
import io
import os
import re
import threading

import numpy as np
from PIL import ExifTags, Image, ImageChops, ImageFilter, ImageOps

from .analyzers import level_of

Image.MAX_IMAGE_PIXELS = 60_000_000

AI_MODEL_NAME = os.getenv("AI_IMAGE_MODEL", "Organika/sdxl-detector")
PRELOAD = os.getenv("AI_IMAGE_PRELOAD", "1") != "0"

AI_TOOLS = ["midjourney", "dall-e", "dall·e", "dalle", "stable diffusion", "stablediffusion", "novelai", "comfyui",
            "automatic1111", "invokeai", "firefly", "imagen", "gemini", "chatgpt", "openai", "leonardo.ai",
            "flux", "ideogram", "bing image creator", "image creator", "nano banana", "sora", "runway", "dreamstudio"]
EDIT_TOOLS = ["photoshop", "gimp", "picsart", "canva", "snapseed", "lightroom", "pixlr", "meitu", "photopea",
              "affinity", "paint.net", "fotor", "polarr", "pixelmator", "inshot", "vsco", "faceapp", "remini"]
AI_SIZES = {512, 576, 640, 704, 768, 832, 896, 960, 1024, 1088, 1152, 1216, 1280, 1344, 1408, 1536, 1792, 2048}

_pipe = None
_pipe_lock = threading.Lock()
_pipe_error: str | None = None


# ---------------------------------------------------------------------------
# Mô hình học sâu (tùy chọn)
# ---------------------------------------------------------------------------
def model_installed() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except ImportError:
        return False


def _get_pipe():
    global _pipe, _pipe_error
    if _pipe is None and _pipe_error is None:
        with _pipe_lock:
            if _pipe is None and _pipe_error is None:
                try:
                    from transformers import pipeline
                    print(f"Đang nạp mô hình phát hiện ảnh AI '{AI_MODEL_NAME}' (lần đầu sẽ tải về)...")
                    _pipe = pipeline("image-classification", model=AI_MODEL_NAME, device=-1)
                    print("Mô hình phát hiện ảnh AI đã sẵn sàng.")
                except Exception as e:  # thiếu thư viện, mất mạng...
                    _pipe_error = str(e)[:200]
                    print("Không nạp được mô hình phát hiện ảnh AI:", _pipe_error)
    return _pipe


def preload_in_background():
    if PRELOAD and model_installed():
        threading.Thread(target=_get_pipe, daemon=True).start()


def _model_probability(img: Image.Image):
    if not model_installed():
        return None, "Chưa cài mô hình học sâu (xem README, mục Kiểm tra ảnh AI)."
    pipe = _get_pipe()
    if pipe is None:
        return None, f"Không nạp được mô hình: {_pipe_error}"
    preds = pipe(img.convert("RGB"), top_k=None)
    ai, real = 0.0, 0.0
    for p in preds:
        lab = p["label"].lower()
        if any(k in lab for k in ("artificial", "fake", "ai", "generated", "synthetic", "sd")) and "human" not in lab:
            ai += p["score"]
        elif any(k in lab for k in ("human", "real", "natural", "authentic")):
            real += p["score"]
    if ai + real == 0:
        return None, f"Nhãn mô hình không nhận ra: {[p['label'] for p in preds]}"
    return ai / (ai + real), None


# ---------------------------------------------------------------------------
# 1. Siêu dữ liệu
# ---------------------------------------------------------------------------
def _xmp(raw: bytes) -> str:
    m = re.search(rb"<x:xmpmeta.*?</x:xmpmeta>", raw, re.S)
    return m.group(0).decode("utf-8", "ignore") if m else ""


def analyze_metadata(img: Image.Image, raw: bytes):
    signals, safe, info = [], [], {}
    strong_ai = False

    exif = {}
    try:
        for k, v in (img.getexif() or {}).items():
            exif[ExifTags.TAGS.get(k, str(k))] = v
        sub = img.getexif().get_ifd(0x8769)  # Exif IFD: thông số chụp
        for k, v in sub.items():
            exif[ExifTags.TAGS.get(k, str(k))] = v
    except Exception:
        pass

    texts = []
    for k, v in (img.info or {}).items():
        if isinstance(v, (str, bytes)) and k not in ("icc_profile", "exif"):
            texts.append(f"{k}: {v[:2000] if isinstance(v, str) else v[:2000].decode('utf-8', 'ignore')}")
    for k in ("Software", "ImageDescription", "Artist", "Make", "Model", "UserComment", "XPComment"):
        if k in exif:
            v = exif[k]
            texts.append(f"{k}: {v.decode('utf-8', 'ignore') if isinstance(v, bytes) else v}")
    xmp = _xmp(raw)
    meta_text = ("\n".join(texts) + "\n" + xmp).lower()

    # Thông số sinh ảnh của Stable Diffusion / ComfyUI
    if "parameters" in (img.info or {}) or ("prompt" in (img.info or {}) and "workflow" in (img.info or {})):
        strong_ai = True
        signals.append({"message": "File chứa thông số sinh ảnh (prompt, seed, sampler) của Stable Diffusion / ComfyUI – ảnh được tạo bằng AI.",
                        "evidence": str((img.info.get("parameters") or img.info.get("prompt") or ""))[:120]})
    # Chuẩn IPTC đánh dấu ảnh AI (dùng trong C2PA của OpenAI, Google, Adobe...)
    if "trainedalgorithmicmedia" in meta_text or b"trainedAlgorithmicMedia" in raw:
        strong_ai = True
        signals.append({"message": "Ảnh được đánh dấu là 'nội dung do thuật toán AI tạo ra' (chuẩn IPTC/C2PA).",
                        "evidence": "trainedAlgorithmicMedia"})
    found = sorted({t for t in AI_TOOLS if t in meta_text})
    if found:
        strong_ai = True
        signals.append({"message": f"Siêu dữ liệu nhắc đến công cụ tạo ảnh AI: {', '.join(found)}.", "evidence": ", ".join(found)})
    edits = sorted({t for t in EDIT_TOOLS if t in meta_text})
    edited = bool(edits)
    if edits:
        signals.append({"message": f"Ảnh đã được lưu bằng phần mềm chỉnh sửa ảnh: {', '.join(edits)} – có thể đã bị sửa nội dung.",
                        "evidence": ", ".join(edits)})
    has_c2pa = b"c2pa" in raw or b"jumb" in raw[:200000]
    if has_c2pa:
        info["C2PA (Content Credentials)"] = "Có"
        if not strong_ai:
            safe.append("Ảnh có chứng chỉ nguồn gốc C2PA – có thể kiểm tra lịch sử ảnh tại contentcredentials.org/verify.")

    make, model = str(exif.get("Make", "")).strip("\x00 "), str(exif.get("Model", "")).strip("\x00 ")
    camera_detail = [k for k in ("ExposureTime", "FNumber", "ISOSpeedRatings", "FocalLength", "DateTimeOriginal") if k in exif]
    camera = bool(make or model) and len(camera_detail) >= 2
    if make or model:
        info["Thiết bị"] = f"{make} {model}".strip()
    if "Software" in exif:
        info["Phần mềm"] = str(exif["Software"])[:60]
    if "DateTimeOriginal" in exif:
        info["Thời điểm chụp"] = str(exif["DateTimeOriginal"])
    if camera and not strong_ai:
        safe.append(f"Có thông tin máy chụp thật ({info['Thiết bị']}) kèm thông số chụp (khẩu độ, tốc độ, ISO...).")
    if not exif and not xmp and not strong_ai:
        info["EXIF"] = "Không có"
        signals.append({"message": "Ảnh không có thông tin máy chụp (EXIF). Ảnh AI thường không có EXIF, nhưng ảnh gửi qua Zalo/Facebook cũng bị xóa EXIF – chỉ là dấu hiệu yếu.",
                        "evidence": ""})
    return {"strong_ai": strong_ai, "edited": edited, "camera": camera, "signals": signals, "safe": safe, "info": info}


# ---------------------------------------------------------------------------
# 2. Dấu vết điểm ảnh
# ---------------------------------------------------------------------------
def noise_sigma(gray: np.ndarray) -> float:
    """Ước lượng độ nhiễu (phương pháp Immerkær 1996). Ảnh chụp thật thường có nhiễu cảm biến."""
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float32)
    g = gray.astype(np.float32)
    h, w = g.shape
    conv = sum(k[i, j] * g[i:h - 2 + i, j:w - 2 + j] for i in range(3) for j in range(3))
    return float(np.sum(np.abs(conv)) * np.sqrt(0.5 * np.pi) / (6 * (w - 2) * (h - 2)))


def spectrum_peak_score(gray: np.ndarray) -> float:
    """Tìm các đỉnh tuần hoàn bất thường trong phổ Fourier của phần nhiễu – dấu vết của bước 'phóng to' (upsampling)
    trong mô hình sinh ảnh. Trả về tỉ lệ đỉnh/nền (càng cao càng đáng ngờ)."""
    g = gray.astype(np.float32)
    n = min(g.shape[0], g.shape[1], 512)
    y0, x0 = (g.shape[0] - n) // 2, (g.shape[1] - n) // 2
    g = g[y0:y0 + n, x0:x0 + n]
    blur = (g + np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) + np.roll(g, -1, 1)) / 5
    resid = (g - blur) * np.hanning(n)[:, None] * np.hanning(n)[None, :]
    mag = np.log1p(np.abs(np.fft.fftshift(np.fft.fft2(resid))))
    c = n // 2
    yy, xx = np.ogrid[:n, :n]
    r = np.sqrt((yy - c) ** 2 + (xx - c) ** 2)
    ring = (r > n * 0.15) & (r < n * 0.48)
    vals = mag[ring]
    return float((np.percentile(vals, 99.97) - np.median(vals)) / (np.std(vals) + 1e-6))


def ela_image(img: Image.Image, quality: int = 90):
    """Error Level Analysis: lưu lại ảnh ở chất lượng JPEG 90 rồi so sánh. Vùng bị ghép/chỉnh sửa
    thường 'sáng' khác hẳn phần còn lại."""
    rgb = img.convert("RGB")
    rgb.thumbnail((800, 800))
    buf = io.BytesIO()
    rgb.save(buf, "JPEG", quality=quality)
    re_img = Image.open(io.BytesIO(buf.getvalue()))
    diff = ImageChops.difference(rgb, re_img)
    arr = np.asarray(diff).astype(np.float32).max(axis=2)
    scale = 255.0 / max(arr.max(), 1)
    vis = ImageOps.autocontrast(Image.fromarray(np.clip(arr * scale, 0, 255).astype(np.uint8)))
    vis = vis.filter(ImageFilter.MaxFilter(3))
    out = io.BytesIO()
    vis.convert("L").save(out, "PNG")
    # độ "không đồng đều" của ELA giữa các ô 32x32 → nghi vùng chỉnh sửa cục bộ
    h, w = arr.shape
    blocks = [arr[i:i + 32, j:j + 32].mean() for i in range(0, h - 31, 32) for j in range(0, w - 31, 32)]
    unevenness = float(np.std(blocks) / (np.mean(blocks) + 1e-6)) if blocks else 0.0
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode(), unevenness


def screen_noise_stats(img: Image.Image) -> tuple[float, float]:
    """Chia ảnh thành ô 8×8. Trả về (tỉ lệ ô gần như một màu, tỉ lệ ô một màu TUYỆT ĐỐI trong số đó).
    Ảnh chụp màn hình thật (kể cả đã nén JPEG) có nền một màu tuyệt đối → tỉ lệ thứ hai thường > 0,8.
    Ảnh do AI vẽ "giống màn hình" (bill, tin nhắn giả) có nhiễu li ti trên nền → tỉ lệ thứ hai thấp."""
    rgb = img.convert("RGB")
    rgb.thumbnail((1200, 1200), Image.Resampling.NEAREST)
    a = np.asarray(rgb).astype(np.int16)
    h, w = (a.shape[0] // 8) * 8, (a.shape[1] // 8) * 8
    if h < 16 or w < 16:
        return 0.0, 1.0
    b = a[:h, :w].reshape(h // 8, 8, w // 8, 8, 3)
    rng = (b.max(axis=(1, 3)) - b.min(axis=(1, 3))).max(axis=-1)
    exact = int((rng == 0).sum())
    near = int(((rng > 0) & (rng <= 6)).sum())
    total = rng.size
    return (exact + near) / total, exact / max(exact + near, 1)


def analyze_pixels(img: Image.Image, fmt: str):
    signals, safe, metrics = [], [], {}
    w, h = img.size
    gray_img = img.convert("L")
    small = gray_img.copy()
    small.thumbnail((1024, 1024))
    gray = np.asarray(small)

    s = 0.0
    sigma = noise_sigma(gray)
    metrics["Độ nhiễu cảm biến"] = round(sigma, 2)
    # Ảnh chụp màn hình / đồ họa có nhiều vùng phẳng tuyệt đối → không áp dụng tiêu chí nhiễu cảm biến
    flat = float(np.mean((np.abs(np.diff(gray.astype(np.int16), axis=1)) == 0)))
    metrics["Tỉ lệ vùng phẳng"] = round(flat, 2)
    lowvar, exact_ratio = screen_noise_stats(img)
    metrics["Ô nền gần một màu"] = round(lowvar, 2)
    metrics["Ô nền một màu tuyệt đối"] = round(exact_ratio, 2)
    doc_like = flat > 0.45 or lowvar >= 0.25
    screen_noise = lowvar >= 0.25 and exact_ratio < 0.6
    if screen_noise:
        s += 0.3
        signals.append({"message": "Ảnh trông như ảnh chụp màn hình / hóa đơn nhưng nền có nhiễu li ti, không phẳng tuyệt đối như ảnh chụp màn hình gốc "
                                   "– dấu hiệu ảnh được TẠO bằng AI, hoặc đã chỉnh sửa / chụp lại rồi xuất lại.",
                        "evidence": f"chỉ {exact_ratio*100:.0f}% ô nền một màu tuyệt đối (ảnh chụp màn hình thật thường trên 80%)"})
    graphic = flat > 0.45 and not screen_noise
    if graphic:
        safe.append("Ảnh giống ảnh chụp màn hình / đồ họa (nhiều vùng một màu) – các chỉ số nhiễu cảm biến không áp dụng.")
    elif sigma < 1.2:
        s += 0.2
        signals.append({"message": f"Ảnh mịn bất thường, gần như không có nhiễu cảm biến (độ nhiễu {sigma:.2f}). Ảnh AI thường 'sạch' quá mức.",
                        "evidence": ""})
    elif sigma > 3:
        s -= 0.1
        safe.append(f"Có nhiễu hạt tự nhiên như ảnh chụp bằng cảm biến máy ảnh (độ nhiễu {sigma:.2f}).")

    peak = spectrum_peak_score(gray)
    metrics["Đỉnh phổ tần số"] = round(peak, 1)
    if peak > 14:
        s += 0.2
        signals.append({"message": "Phổ tần số có các đỉnh lặp lại đều đặn – dấu vết thường gặp của bước phóng to ảnh trong mô hình sinh ảnh AI.",
                        "evidence": f"chỉ số {peak:.1f}"})

    metrics["Kích thước"] = f"{w}×{h}"
    if w in AI_SIZES and h in AI_SIZES and w % 64 == 0 and h % 64 == 0:
        s += 0.1
        signals.append({"message": f"Kích thước {w}×{h} trùng với kích thước mặc định của các công cụ tạo ảnh AI.", "evidence": ""})

    ela_url, uneven = ela_image(img)
    metrics["Độ lệch ELA"] = round(uneven, 2)
    if fmt == "JPEG" and uneven > 1.1:
        s += 0.1
        signals.append({"message": "Bản đồ ELA có vùng sáng lệch hẳn phần còn lại – có thể ảnh đã bị cắt ghép/chỉnh sửa cục bộ (xem ảnh ELA).",
                        "evidence": ""})
    return {"score": float(np.clip(s, 0, 1)), "signals": signals, "safe": safe, "metrics": metrics, "ela": ela_url,
            "doc_like": doc_like, "screen_noise": screen_noise}


VISION_REVIEW_PROMPT = """Bạn là chuyên viên kiểm tra ảnh. Hãy quan sát ảnh và trả về JSON:
{"is_document": true/false (ảnh là hóa đơn, biên lai chuyển khoản, ảnh chụp màn hình ứng dụng, giấy tờ),
 "document_type": "mô tả ngắn",
 "ai_cues": ["chỉ liệt kê dấu hiệu NHÌN THẤY RÕ thường gặp ở ảnh tạo bằng AI: chữ/số méo, nhòe, sai dấu tiếng Việt; logo sai; chi tiết vô nghĩa; tay/ngón/tai/răng biến dạng; ánh sáng, bóng đổ, phối cảnh không khớp; nền quá mịn"],
 "edit_cues": ["chỉ liệt kê dấu hiệu chỉnh sửa NHÌN THẤY RÕ: font/cỡ chữ của một vùng khác phần còn lại, chữ không thẳng hàng, vùng nền lệch màu, viền cắt ghép"],
 "assessment": "low" | "medium" | "high"}
Không đoán khi không thấy rõ; nén ảnh, mờ, chụp màn hình có thể gây lỗi tương tự. Chỉ trả về JSON."""


def vision_review(raw: bytes, mime: str) -> dict | None:
    """Nhờ mô hình thị giác (Groq) quan sát dấu hiệu ảnh AI / chỉnh sửa. Đây là MỘT tín hiệu, không phải máy phán quyết."""
    from . import statement  # dùng chung khóa và địa chỉ Groq
    if not statement.GROQ_API_KEY:
        return None
    import json
    import urllib.request
    payload = {"model": statement.GROQ_VISION_MODEL, "temperature": 0, "response_format": {"type": "json_object"},
               "messages": [{"role": "user", "content": [
                   {"type": "text", "text": VISION_REVIEW_PROMPT},
                   {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(raw).decode()}"}}]}]}
    req = urllib.request.Request(statement.GROQ_CHAT_URL, data=json.dumps(payload).encode(), method="POST", headers={
        "Authorization": f"Bearer {statement.GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "safe-bank-ai/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            content = json.loads(r.read())["choices"][0]["message"]["content"]
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.S)
        m = re.search(r"\{.*\}", content, re.S)
        data = json.loads(m.group(0) if m else content)
        return {"is_document": bool(data.get("is_document")), "document_type": str(data.get("document_type") or ""),
                "ai_cues": [str(x) for x in (data.get("ai_cues") or [])][:5],
                "edit_cues": [str(x) for x in (data.get("edit_cues") or [])][:5],
                "assessment": str(data.get("assessment") or "low").lower()}
    except Exception as e:
        print("Groq vision (ảnh AI) lỗi:", e)
        return None


# ---------------------------------------------------------------------------
# Tổng hợp
# ---------------------------------------------------------------------------
ADVICE = {
    "low": ["Chưa thấy dấu hiệu AI rõ ràng, nhưng điều đó KHÔNG chứng minh ảnh là thật.",
            "Với ảnh giấy tờ, chuyển khoản, người thân gặp nạn: luôn xác minh lại qua một kênh khác."],
    "medium": ["Đừng tin ngay nội dung trong ảnh. Tìm nguồn gốc ảnh bằng Google Lens / tìm kiếm ảnh ngược.",
               "Nếu ảnh dùng để vay tiền, nhờ chuyển khoản, chứng minh danh tính: gọi điện trực tiếp để xác minh.",
               "Quan sát kỹ: bàn tay, ngón tay, chữ viết, tai, trang sức, nền phía sau thường bị lỗi ở ảnh AI."],
    "high": ["Nhiều khả năng ảnh do AI tạo ra hoặc đã bị chỉnh sửa. KHÔNG dùng ảnh này làm căn cứ chuyển tiền.",
             "Kẻ gian dùng ảnh/video Deepfake để giả làm người thân, cán bộ, nhân viên ngân hàng: hãy gọi lại số quen thuộc để xác minh.",
             "Khi gọi video, yêu cầu người kia quay ngang mặt, đưa tay qua mặt – Deepfake thường bị méo hình.",
             "Báo cáo tài khoản phát tán ảnh giả mạo cho nền tảng mạng xã hội và canhbao.khonggianmang.vn."],
}


def analyze_image(raw: bytes, use_vision: bool = True) -> dict:
    img = Image.open(io.BytesIO(raw))
    fmt = img.format or "?"
    img.load()
    meta = analyze_metadata(img, raw)
    pix = analyze_pixels(img, fmt)
    model_p, model_note = _model_probability(img)
    vis = vision_review(raw, Image.MIME.get(fmt, "image/png")) if use_vision else None

    heuristic = pix["score"] + (0.1 if any("EXIF" in s["message"] for s in meta["signals"]) else 0)
    if meta["camera"]:
        heuristic -= 0.15
    heuristic = float(np.clip(heuristic, 0, 1))
    vis_signals = []
    vis_add = 0.0
    if vis:
        cues = vis["ai_cues"] + vis["edit_cues"]
        for c in vis["ai_cues"]:
            vis_signals.append({"message": f"AI thị giác nhận thấy dấu hiệu ảnh tổng hợp: {c}", "evidence": "Groq vision"})
        for c in vis["edit_cues"]:
            vis_signals.append({"message": f"AI thị giác nhận thấy dấu hiệu chỉnh sửa: {c}", "evidence": "Groq vision"})
        if vis["assessment"] == "high" and cues:
            vis_add = 0.25
        elif vis["assessment"] == "medium" or cues:
            vis_add = 0.1

    if model_p is not None:
        score = 0.7 * model_p + 0.3 * heuristic + vis_add
        if meta["camera"]:
            score -= 0.1
    else:
        # Không có mô hình học sâu: dấu vết điểm ảnh là tín hiệu yếu → tối đa "Cần xác minh",
        # trừ khi có từ 2 tín hiệu độc lập (vd nền nhiễu + AI thị giác).
        n_indep = len(pix["signals"]) + (1 if vis_add >= 0.25 else 0)
        cap = 0.75 if (n_indep >= 2 and (pix["screen_noise"] or vis_add >= 0.25)) else 0.59
        score = min(0.2 + heuristic + vis_add, cap)
    if meta["strong_ai"]:
        score = max(score, 0.95)
    if meta["edited"]:
        score = max(score, 0.6)
    # Không có thông tin nguồn gốc (máy ảnh / C2PA) → "Chưa xác định": không thể xác nhận ảnh là thật
    no_provenance = not meta["camera"] and not meta["strong_ai"]
    if no_provenance:
        score = max(score, 0.3)
    score = float(np.clip(score, 0, 1))
    lv, code = level_of(score)

    signals = meta["signals"] + pix["signals"] + vis_signals
    if model_p is not None and model_p >= 0.5:
        signals.insert(0, {"message": f"Mô hình học sâu đánh giá {model_p*100:.0f}% khả năng ảnh do AI tạo ra.", "evidence": AI_MODEL_NAME})
    safe = meta["safe"] + ([] if meta["strong_ai"] or pix["screen_noise"] else pix["safe"])
    if model_p is not None and model_p < 0.5:
        safe.insert(0, f"Mô hình học sâu đánh giá ảnh giống ảnh thật ({(1-model_p)*100:.0f}%).")
    if no_provenance:
        safe.append("Ảnh không có thông tin nguồn gốc (máy chụp, chứng chỉ C2PA) nên không thể xác nhận là ảnh thật. Thiếu metadata "
                    "cũng KHÔNG chứng minh ảnh giả (mạng xã hội thường xóa metadata).")

    # Ngôn ngữ kết luận theo tài liệu huấn luyện (mục 4.3)
    if meta["strong_ai"]:
        verdict = "Có dấu hiệu tổng hợp (AI) – có dấu vân tay công cụ AI trong file"
    elif meta["edited"] or score >= 0.6:
        verdict = "Có dấu hiệu chỉnh sửa / tổng hợp – xem các dấu hiệu bên dưới"
    elif meta["camera"] and signals:
        verdict = "Bằng chứng mâu thuẫn – có thông tin máy chụp nhưng cũng có dấu hiệu bất thường"
    elif meta["camera"]:
        verdict = "Có thông tin máy chụp (metadata vẫn có thể bị sửa)"
    else:
        verdict = "Chưa xác định – chưa đủ bằng chứng để kết luận ảnh thật hay giả"

    advice = list(ADVICE[code])
    if pix["doc_like"] or (vis and vis["is_document"]):
        advice.insert(0, "Ảnh giống hóa đơn / ảnh chụp màn hình giao dịch: dùng chế độ “Ảnh hóa đơn chuyển khoản” để kiểm tra số tiền, "
                         "mã giao dịch. Chỉ tin khi thấy tiền vào trong app ngân hàng của chính bạn.")
    return {
        "module": "image_check", "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(model_p, 3) if model_p is not None else None,
        "model_used": AI_MODEL_NAME if model_p is not None else None, "model_note": model_note,
        "signals": signals, "safe_signals": safe, "advice": advice, "verdict": verdict,
        "looks_like_document": bool(pix["doc_like"] or (vis and vis["is_document"])), "vision": vis,
        "screen_noise": bool(pix["screen_noise"]),
        "metadata": {"Định dạng": fmt, **meta["info"]}, "metrics": pix["metrics"], "ela_image": pix["ela"],
        "edited_software": meta["edited"], "ai_metadata": meta["strong_ai"],
    }
