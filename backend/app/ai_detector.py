"""
Bộ phát hiện ảnh do AI tạo – mô hình Community Forensics (CVPR 2025, OwensLab, giấy phép MIT cho mô hình).
  - Huấn luyện bởi nhóm tác giả trên ảnh của 4.803 mô hình tạo ảnh khác nhau (bộ dữ liệu CommunityForensics).
  - Kiến trúc ViT-Small/16, ảnh vào 224×224 (tiền xử lý: resize cạnh ngắn 256, cắt giữa 224, chuẩn hóa ImageNet).
  - Chạy bằng NumPy thuần (không cần PyTorch) để vừa RAM máy chủ miễn phí: ~87MB trọng số, ~1 giây/ảnh.

Mô hình chỉ trả lời câu hỏi "ảnh có do AI TẠO RA không", KHÔNG phát hiện ảnh thật bị chỉnh sửa (cắt ghép, sửa số).
Trọng số tải tự động từ Hugging Face lần đầu dùng (hoặc lúc build) vào models/commfor224.safetensors.
"""
from __future__ import annotations

import io
import json
import os
import struct
import time

LAST_MS = None  # thời gian chạy mô hình lần gần nhất (ms), để theo dõi tốc độ
import threading
import urllib.request

import numpy as np
from PIL import Image

MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")
WEIGHTS = os.path.join(MODEL_DIR, "commfor224.safetensors")
WEIGHTS_URL = "https://huggingface.co/OwensLab/commfor-model-224/resolve/main/model.safetensors"
NAME = "Community Forensics ViT-S/16 (OwensLab, CVPR 2025)"
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
DEPTH, HEADS, DIM = 12, 6, 384

_w: dict | None = None
_lock = threading.Lock()
_err: str | None = None


def enabled() -> bool:
    return os.getenv("AI_DETECTOR", "1") != "0"


def _download():
    os.makedirs(MODEL_DIR, exist_ok=True)
    tmp = WEIGHTS + ".part"
    req = urllib.request.Request(WEIGHTS_URL, headers={"User-Agent": "safe-bank-ai/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, WEIGHTS)


def _load_safetensors(path: str) -> dict:
    # Ánh xạ tệp trọng số vào bộ nhớ (memmap): không chép 87 MB vào RAM của tiến trình,
    # hệ điều hành tự nạp/nhả trang khi cần → an toàn cho máy chủ miễn phí 512 MB.
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        header = json.loads(f.read(n))
    base = 8 + n
    mm = np.memmap(path, dtype=np.uint8, mode="r")
    out = {}
    for k, v in header.items():
        if k == "__metadata__":
            continue
        assert v["dtype"] == "F32"
        s, e = v["data_offsets"]
        out[k.removeprefix("vit.")] = mm[base + s: base + e].view(np.float32).reshape(v["shape"])
    # chuẩn bị sẵn: chiếu patch thành ma trận, chuyển vị các lớp tuyến tính
    w = {"patch_w": out["patch_embed.proj.weight"].reshape(DIM, -1).T, "patch_b": out["patch_embed.proj.bias"],
         "cls": out["cls_token"].reshape(1, DIM), "pos": out["pos_embed"].reshape(-1, DIM),
         "norm_w": out["norm.weight"], "norm_b": out["norm.bias"], "head_w": out["head.weight"].T, "head_b": out["head.bias"]}
    for i in range(DEPTH):
        p = f"blocks.{i}."
        for name in ("attn.qkv", "attn.proj", "mlp.fc1", "mlp.fc2"):
            w[p + name + ".w"] = out[p + name + ".weight"].T
            w[p + name + ".b"] = out[p + name + ".bias"]
        for name in ("norm1", "norm2"):
            w[p + name + ".w"] = out[p + name + ".weight"]
            w[p + name + ".b"] = out[p + name + ".bias"]
    return w


def load() -> dict | None:
    """Nạp trọng số (tải về nếu chưa có). Lỗi thì trả None và ghi lý do, công cụ vẫn chạy bằng các tín hiệu khác."""
    global _w, _err
    if _w is not None or not enabled():
        return _w
    with _lock:
        if _w is None:
            try:
                if not os.path.exists(WEIGHTS):
                    _download()
                _w = _load_safetensors(WEIGHTS)
                _err = None
            except Exception as e:  # noqa: BLE001
                _err = f"Chưa nạp được mô hình phát hiện ảnh AI: {e}"
                print(_err)
    return _w


def status() -> dict:
    return {"name": NAME, "ready": _w is not None, "error": _err, "weights_present": os.path.exists(WEIGHTS)}


def _ln(x, g, b, eps=1e-6):
    m = x.mean(-1, keepdims=True)
    v = ((x - m) ** 2).mean(-1, keepdims=True)
    return (x - m) / np.sqrt(v + eps) * g + b


def _gelu(x):
    from scipy.special import erf
    return 0.5 * x * (1.0 + erf(x / np.sqrt(2.0)))


def preprocess(img: Image.Image) -> np.ndarray:
    img = img.convert("RGB")
    w, h = img.size
    s = 256 / min(w, h)
    img = img.resize((max(256, round(w * s)), max(256, round(h * s))), Image.BILINEAR)
    w, h = img.size
    left, top = (w - 224) // 2, (h - 224) // 2
    img = img.crop((left, top, left + 224, top + 224))
    a = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    return a  # H, W, C


def _forward(w: dict, a: np.ndarray) -> float:
    # patch 16×16 → vector theo thứ tự (C, kh, kw) giống Conv2d của PyTorch
    p = a.reshape(14, 16, 14, 16, 3).transpose(0, 2, 4, 1, 3).reshape(196, 3 * 16 * 16)
    x = p @ w["patch_w"] + w["patch_b"]
    x = np.concatenate([w["cls"], x], 0) + w["pos"]
    hd = DIM // HEADS
    for i in range(DEPTH):
        q = f"blocks.{i}."
        y = _ln(x, w[q + "norm1.w"], w[q + "norm1.b"])
        qkv = (y @ w[q + "attn.qkv.w"] + w[q + "attn.qkv.b"]).reshape(-1, 3, HEADS, hd).transpose(1, 2, 0, 3)
        att = qkv[0] @ qkv[1].transpose(0, 2, 1) / np.sqrt(hd)
        att = np.exp(att - att.max(-1, keepdims=True))
        att /= att.sum(-1, keepdims=True)
        o = (att @ qkv[2]).transpose(1, 0, 2).reshape(-1, DIM)
        x = x + o @ w[q + "attn.proj.w"] + w[q + "attn.proj.b"]
        y = _ln(x, w[q + "norm2.w"], w[q + "norm2.b"])
        x = x + _gelu(y @ w[q + "mlp.fc1.w"] + w[q + "mlp.fc1.b"]) @ w[q + "mlp.fc2.w"] + w[q + "mlp.fc2.b"]
    x = _ln(x, w["norm_w"], w["norm_b"])
    logit = float((x[0] @ w["head_w"] + w["head_b"])[0])
    return logit


def predict(raw_or_img) -> float | None:
    """Xác suất ảnh do AI tạo (0–1), hoặc None nếu mô hình chưa sẵn sàng."""
    w = load()
    if w is None:
        return None
    img = raw_or_img if isinstance(raw_or_img, Image.Image) else Image.open(io.BytesIO(raw_or_img))
    global LAST_MS
    t0 = time.perf_counter()
    logit = _forward(w, preprocess(img))
    LAST_MS = int((time.perf_counter() - t0) * 1000)
    return float(1 / (1 + np.exp(-logit)))
