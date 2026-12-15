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
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import ExifTags, Image, ImageChops, ImageFilter, ImageOps

from . import net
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
    """Ưu tiên mô hình Community Forensics (NumPy, chạy được trên máy chủ miễn phí); không có thì dùng mô hình transformers tùy chọn."""
    from . import ai_detector
    if ai_detector.enabled():
        try:
            p = ai_detector.predict(img)
            if p is not None:
                return p, None
        except Exception as e:  # noqa: BLE001
            print("Mô hình Community Forensics lỗi:", e)
    return _hf_model_probability(img)


def ai_detector_ready() -> bool:
    from . import ai_detector
    return ai_detector.status()["ready"]


def model_name() -> str:
    from . import ai_detector
    return ai_detector.NAME if ai_detector.status()["ready"] else AI_MODEL_NAME


def _hf_model_probability(img: Image.Image):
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


def forensic_map(img: Image.Image, block: int = 16) -> dict:
    """Bản đồ vùng nghi bị chỉnh sửa, ghép từ 2 phép đo theo từng ô 16×16 (ảnh thu nhỏ tối đa 800px):
      - ELA chuẩn hóa theo độ chi tiết của ô (ô nhiều chữ/cạnh vốn có ELA cao, nên chia cho năng lượng cạnh);
      - nhiễu nền (phần dư sau khi làm mờ) chuẩn hóa tương tự.
    Ô lệch mạnh so với trung vị của ảnh (độ lệch chuẩn hóa > 3,5) được tô đỏ. Đây là vùng CẦN XEM BẰNG MẮT, không phải kết luận."""
    rgb = img.convert("RGB")
    rgb.thumbnail((800, 800))
    buf = io.BytesIO()
    rgb.save(buf, "JPEG", quality=90)
    ela = np.asarray(ImageChops.difference(rgb, Image.open(io.BytesIO(buf.getvalue())))).astype(np.float32).max(axis=2)
    g = np.asarray(rgb.convert("L")).astype(np.float32)
    gx = np.abs(np.diff(g, axis=1, append=g[:, -1:]))
    gy = np.abs(np.diff(g, axis=0, append=g[-1:, :]))
    grad = gx + gy
    blur = (g + np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) + np.roll(g, -1, 1)) / 5
    resid = np.abs(g - blur)
    h, w = (g.shape[0] // block) * block, (g.shape[1] // block) * block
    if h < block * 4 or w < block * 4:
        return {"image": None, "suspicious_pct": 0.0, "noise_inconsistency": 0.0, "blocks": 0}

    def bmean(a):
        return a[:h, :w].reshape(h // block, block, w // block, block).mean(axis=(1, 3))
    e, gr, rs = bmean(ela), bmean(grad), bmean(resid)
    textured = gr > 2.0  # bỏ qua ô phẳng hoàn toàn (nền một màu) – không có thông tin
    textured[0, :] = textured[-1, :] = False  # bỏ viền ảnh (phép làm mờ cuộn vòng gây sai số ở mép)
    textured[:, 0] = textured[:, -1] = False
    ratio_e = e / (gr + 4.0)
    ratio_n = rs / (gr + 4.0)

    def robust_z(a):
        v = a[textured]
        if v.size < 20:
            return np.zeros_like(a)
        med = np.median(v)
        mad = np.median(np.abs(v - med)) * 1.4826 + 1e-6
        return (a - med) / mad
    z = np.maximum(robust_z(ratio_e), np.abs(robust_z(ratio_n))) * textured
    hot = z > 8
    # bỏ ô lẻ loi: chỉ giữ ô có ít nhất 1 ô nóng kề bên (vùng chỉnh sửa thường liền mạch)
    pad = np.pad(hot, 1)
    neigh = sum(np.roll(np.roll(pad, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))[1:-1, 1:-1] - hot
    hot = hot & (neigh >= 1)
    pct = float(hot.sum() / max(textured.sum(), 1))
    zn = robust_z(ratio_n)[textured]
    noise_incons = float(np.mean(np.abs(zn) > 8)) if zn.size else 0.0
    # ảnh minh họa: ảnh gốc làm mờ + ô đỏ
    base = rgb.crop((0, 0, w, h)).convert("L").convert("RGB")
    over = np.asarray(base).astype(np.float32) * 0.7
    # lớp ELA mờ (màu vàng) để người xem tự so sánh độ "sáng" giữa các vùng
    ela_c = np.clip(ela[:h, :w] / max(float(np.percentile(ela, 99.5)), 1.0), 0, 1)[..., None]
    over = over * (1 - 0.45 * ela_c) + np.array([255, 200, 0]) * 0.45 * ela_c
    mask = np.kron(hot, np.ones((block, block))).astype(bool)
    over[mask] = over[mask] * 0.35 + np.array([255, 30, 30]) * 0.65
    out = io.BytesIO()
    Image.fromarray(over.astype(np.uint8)).save(out, "JPEG", quality=80)
    return {"image": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode(), "suspicious_pct": round(pct, 3),
            "noise_inconsistency": round(noise_incons, 3), "blocks": int(textured.sum())}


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
        net.groq_take()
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


_pool = ThreadPoolExecutor(4)


def _vision_bytes(img: Image.Image) -> tuple[bytes, str]:
    """Gửi ảnh đã thu nhỏ (≤1280px) cho Groq: nhanh hơn nhiều so với ảnh gốc vài MB."""
    v = img.convert("RGB")
    v.thumbnail((1280, 1280))
    b = io.BytesIO()
    v.save(b, "JPEG", quality=88)
    return b.getvalue(), "image/jpeg"


_HEAVY = __import__("threading").Semaphore(1)  # máy chủ miễn phí 512 MB: mỗi lúc chỉ phân tích 1 ảnh


def analyze_image(raw: bytes, use_vision: bool = True) -> dict:
    with _HEAVY:
        t0 = __import__("time").perf_counter()
        try:
            r = _analyze_image(raw, use_vision)
            r["elapsed_ms"] = int((__import__("time").perf_counter() - t0) * 1000)
            from . import ai_detector
            r["detector_ms"] = ai_detector.LAST_MS
            return r
        finally:
            __import__("gc").collect()


def _analyze_image(raw: bytes, use_vision: bool = True) -> dict:
    t0 = time.time()
    img = Image.open(io.BytesIO(raw))
    fmt = img.format or "?"
    img.load()
    work = img.copy()
    if max(work.size) > 1600:  # thu nhỏ một lần cho các phép đo điểm ảnh (giữ nguyên kích thước gốc để báo cáo)
        work.thumbnail((1600, 1600))
    # chạy song song: Groq (mạng) + mô hình học sâu + các phép đo điểm ảnh
    f_vis = _pool.submit(vision_review, *_vision_bytes(img)) if use_vision else None
    f_model = _pool.submit(_model_probability, work)
    f_map = _pool.submit(forensic_map, work)
    meta = analyze_metadata(img, raw)
    pix = analyze_pixels(work, fmt)
    pix["metrics"]["Kích thước"] = f"{img.size[0]}×{img.size[1]}"
    model_p, model_note = f_model.result()
    fmap = f_map.result()
    vis = f_vis.result() if f_vis else None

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

    # Dấu vết điểm ảnh là tín hiệu yếu → tối đa "Rủi ro trung bình", trừ khi có từ 2 tín hiệu độc lập (vd nền nhiễu + AI thị giác).
    n_indep = len(pix["signals"]) + (1 if vis_add >= 0.25 else 0)
    cap = 0.75 if (n_indep >= 2 and (pix["screen_noise"] or vis_add >= 0.25)) else 0.49
    score = min(0.2 + heuristic + vis_add, cap)
    if model_p is not None:
        # Mô hình học sâu chỉ được NÂNG điểm: trên tập đánh giá nó gần như không báo nhầm ảnh thật,
        # nhưng bỏ sót khá nhiều ảnh AI đã bị nén lại (JPEG) – nên điểm thấp của mô hình không chứng minh ảnh thật.
        m_score = 0.7 * model_p + 0.3 * heuristic + vis_add - (0.1 if meta["camera"] else 0)
        score = max(score, m_score)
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
        signals.insert(0, {"message": f"Mô hình học sâu (huấn luyện trên ảnh của hàng nghìn công cụ tạo ảnh) đánh giá {model_p*100:.0f}% khả năng ảnh do AI tạo ra.", "evidence": model_name()})
    safe = meta["safe"] + ([] if meta["strong_ai"] or pix["screen_noise"] else pix["safe"])
    if model_p is not None and model_p < 0.5:
        safe.insert(0, f"Mô hình học sâu chưa thấy dấu hiệu ảnh AI ({model_p*100:.0f}% khả năng AI). Lưu ý: ảnh đã bị nén qua Zalo/Facebook "
                       "có thể làm mô hình bỏ sót ảnh AI.")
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

    edit_checks, ai_checks = build_checklists(meta, pix, fmap, vis, model_p, img, fmt)
    n_edit = sum(c["status"] == "Có dấu hiệu" for c in edit_checks)
    n_ai = sum(c["status"] == "Có dấu hiệu" for c in ai_checks)
    if meta["edited"] or n_edit >= 2:
        edit_verdict = ("Có dấu hiệu chỉnh sửa", "high")
    elif n_edit == 1:
        edit_verdict = ("Có 1 dấu hiệu cần xem kỹ – chưa đủ kết luận ảnh bị sửa", "medium")
    else:
        edit_verdict = ("Không thấy dấu hiệu chỉnh sửa rõ ràng (không có nghĩa ảnh chắc chắn nguyên gốc)", "low")
    if meta["strong_ai"] or (model_p is not None and model_p >= 0.8) or n_ai >= 3:
        ai_verdict = ("Có dấu hiệu ảnh do AI tạo", "high")
    elif n_ai >= 1:
        ai_verdict = (f"Có {n_ai} dấu hiệu nghi do AI tạo – cần xác minh thêm", "medium")
    elif meta["camera"]:
        ai_verdict = ("Không thấy dấu hiệu AI; có thông tin máy chụp thật", "low")
    else:
        ai_verdict = ("Không thấy dấu hiệu AI rõ ràng – nhưng chưa xác nhận được nguồn gốc", "low")

    advice = list(ADVICE[code])
    if pix["doc_like"] or (vis and vis["is_document"]):
        advice.insert(0, "Ảnh giống hóa đơn / ảnh chụp màn hình giao dịch: dùng chế độ “Ảnh hóa đơn chuyển khoản” để kiểm tra số tiền, "
                         "mã giao dịch. Chỉ tin khi thấy tiền vào trong app ngân hàng của chính bạn.")
    return {
        "module": "image_check", "score": round(score, 3), "level": lv, "level_code": code,
        "ml_probability": round(model_p, 3) if model_p is not None else None,
        "model_used": model_name() if model_p is not None else None, "model_note": model_note,
        "signals": signals, "safe_signals": safe, "advice": advice, "verdict": verdict,
        "looks_like_document": bool(pix["doc_like"] or (vis and vis["is_document"])), "vision": vis,
        "screen_noise": bool(pix["screen_noise"]),
        "metadata": {"Định dạng": fmt, **meta["info"]}, "metrics": pix["metrics"], "ela_image": pix["ela"],
        "edited_software": meta["edited"], "ai_metadata": meta["strong_ai"],
        "edit_verdict": {"text": edit_verdict[0], "level": edit_verdict[1]}, "ai_verdict": {"text": ai_verdict[0], "level": ai_verdict[1]},
        "edit_checks": edit_checks, "ai_checks": ai_checks, "heatmap_image": fmap["image"],
        "suspicious_area_pct": fmap["suspicious_pct"], "elapsed_ms": int((time.time() - t0) * 1000),
    }


OK, BAD, NA, LOOK = "Không thấy dấu hiệu", "Có dấu hiệu", "Không áp dụng / chưa kiểm tra", "Cần xem bằng mắt"


def build_checklists(meta, pix, fmap, vis, model_p, img, fmt):
    m = pix["metrics"]
    exif = img.getexif() if hasattr(img, "getexif") else {}
    dt_mod, dt_orig = exif.get(306), None
    try:
        dt_orig = exif.get_ifd(0x8769).get(36867)
    except Exception:  # noqa: BLE001
        pass
    edit = [
        {"code": "E1", "name": "Phần mềm chỉnh sửa trong metadata", "status": BAD if meta["edited"] else OK,
         "detail": meta["info"].get("Phần mềm", "Không ghi nhận Photoshop, Canva, PicsArt…")},
        {"code": "E2", "name": "Thời gian sửa file khác thời gian chụp",
         "status": NA if not (dt_mod and dt_orig) else (BAD if str(dt_mod) != str(dt_orig) else OK),
         "detail": f"chụp {dt_orig}, sửa {dt_mod}" if dt_mod and dt_orig else "Không có đủ hai mốc thời gian trong EXIF"},
        {"code": "E3", "name": "Mức nén (ELA) đồng đều trên toàn ảnh",
         "status": (BAD if m.get("Độ lệch ELA", 0) > 1.1 else OK) if fmt == "JPEG" else NA,
         "detail": f"độ lệch ELA {m.get('Độ lệch ELA')} (ngưỡng 1,1)" if fmt == "JPEG" else "Chỉ áp dụng cho ảnh JPEG"},
        {"code": "E4", "name": "Nhiễu nền nhất quán giữa các vùng",
         "status": BAD if fmap["noise_inconsistency"] > 0.02 else OK if fmap["blocks"] else NA,
         "detail": f"{fmap['noise_inconsistency']*100:.1f}% ô có nhiễu lệch hẳn phần còn lại (ngưỡng 2%)"},
        {"code": "E5", "name": "Bản đồ vùng cần xem kỹ (chỉ báo phụ)", "status": LOOK if fmap["suspicious_pct"] >= 0.015 else OK if fmap["blocks"] else NA,
         "detail": f"{fmap['suspicious_pct']*100:.1f}% vùng chi tiết bị tô đỏ. Chữ to, logo trên ảnh chụp màn hình cũng có thể bị tô – hãy so vùng đỏ với số tiền, tên, mã giao dịch. Không dùng riêng chỉ báo này để kết luận."},
        {"code": "E6", "name": "AI thị giác (Groq) thấy dấu hiệu sửa",
         "status": NA if not vis else (BAD if vis["edit_cues"] else OK), "detail": "; ".join(vis["edit_cues"]) if vis and vis["edit_cues"] else ("Cần GROQ_API_KEY" if not vis else "Không thấy font, căn lề, màu nền bất thường")},
    ]
    doc = pix["doc_like"]
    ai = [
        {"code": "A1", "name": "Dấu vân tay công cụ AI trong file (C2PA, IPTC, thông số Stable Diffusion)", "status": BAD if meta["strong_ai"] else OK,
         "detail": "Có ghi nhận công cụ AI" if meta["strong_ai"] else "Không có"},
        {"code": "A2", "name": "Thông tin máy chụp thật (EXIF)", "status": OK if meta["camera"] else NA,
         "detail": meta["info"].get("Thiết bị", "Không có EXIF máy chụp – ảnh qua Zalo/Facebook cũng bị xóa, nên không tính là dấu hiệu AI")},
        {"code": "A3", "name": "Nền ảnh chụp màn hình phẳng tuyệt đối" if doc else "Nhiễu cảm biến tự nhiên",
         "status": (BAD if pix["screen_noise"] else OK) if doc else (BAD if m.get("Độ nhiễu cảm biến", 9) < 1.2 else OK),
         "detail": (f"{m.get('Ô nền một màu tuyệt đối', 0)*100:.0f}% ô nền một màu tuyệt đối (ảnh chụp màn hình thật thường > 80%)" if doc
                    else f"độ nhiễu {m.get('Độ nhiễu cảm biến')} (ảnh AI thường < 1,2)")},
        {"code": "A4", "name": "Phổ tần số không có đỉnh lặp lại", "status": BAD if m.get("Đỉnh phổ tần số", 0) > 14 else OK,
         "detail": f"chỉ số {m.get('Đỉnh phổ tần số')} (ngưỡng 14)"},
        {"code": "A5", "name": "Kích thước không trùng mặc định công cụ AI",
         "status": BAD if any("Kích thước" in x["message"] for x in pix["signals"]) else OK, "detail": m.get("Kích thước", "")},
        {"code": "A6", "name": "Mô hình học sâu phát hiện ảnh AI",
         "status": NA if model_p is None else (BAD if model_p >= 0.5 else OK),
         "detail": "Mô hình chưa sẵn sàng" if model_p is None else f"{model_p*100:.0f}% khả năng ảnh AI (Community Forensics)"},
        {"code": "A7", "name": "AI thị giác (Groq) thấy chi tiết bất thường",
         "status": NA if not vis else (BAD if vis["ai_cues"] else OK), "detail": "; ".join(vis["ai_cues"]) if vis and vis["ai_cues"] else ("Cần GROQ_API_KEY" if not vis else "Không thấy chữ méo, tay/ngón biến dạng, logo sai")},
    ]
    return edit, ai
