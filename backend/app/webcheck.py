"""Kiểm tra một WEBSITE: tuổi tên miền, chứng chỉ SSL, chuỗi chuyển hướng, nội dung trang.

Mọi kết quả đều kèm BẰNG CHỨNG (ngày đăng ký, nhà cấp chứng chỉ, ô nhập trên trang...). Khi không tra được
(mạng chặn, tên miền .vn không có RDAP...), kết quả ghi rõ "không tra được", không đoán.

An toàn: chỉ truy cập http/https cổng 80/443, chặn địa chỉ IP nội bộ (chống SSRF), giới hạn 600 KB, 8 giây.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html import unescape  # noqa: F401 (dùng lại ở lookup)

from .data_gen import LEGIT_DOMAINS
from . import net
from .features import match_text_rules, normalize_text

UA = "Mozilla/5.0 (compatible; SafeBankAI-check/1.0)"
MAX_BYTES = 600_000
_cache: dict[str, tuple[float, object]] = {}

BRANDS = {  # thương hiệu hay bị nhái → tên miền chính thức
    "vietcombank": ["vietcombank.com.vn"], "vietinbank": ["vietinbank.vn"], "bidv": ["bidv.com.vn"], "agribank": ["agribank.com.vn"],
    "techcombank": ["techcombank.com", "techcombank.com.vn"], "mbbank": ["mbbank.com.vn"], "mb bank": ["mbbank.com.vn"],
    "acb": ["acb.com.vn"], "vpbank": ["vpbank.com.vn"], "sacombank": ["sacombank.com.vn"], "tpbank": ["tpb.vn", "tpbank.vn"],
    "momo": ["momo.vn"], "zalopay": ["zalopay.vn"], "vneid": ["vneid.gov.vn"], "bao hiem xa hoi": ["baohiemxahoi.gov.vn"],
    "dich vu cong": ["dichvucong.gov.vn"], "shopee": ["shopee.vn"], "lazada": ["lazada.vn"], "evn": ["evn.com.vn"],
}


def _cached(key: str, ttl: int, fn):
    """Kết quả tốt giữ lâu; lỗi mạng chỉ giữ 2 phút để sớm thử lại."""
    return net.cached(key, ttl, fn, ok=lambda v: not isinstance(v, dict) or v.get("ok") or v.get("invalid")
                      or "chưa có" in str(v.get("error", "")))


def registrable(host: str) -> str:
    parts = host.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "edu", "gov", "info", "biz", "name", "pro", "health", "ac", "co", "int"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _host_problem(host: str) -> str | None:
    """None nếu được phép truy cập; ngược lại trả lý do."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return "Không phân giải được tên miền (tên miền không tồn tại hoặc mạng chặn)"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return "Địa chỉ trỏ tới mạng nội bộ – không truy cập"
    return None


def _days(dt: datetime) -> int:
    return (datetime.now(timezone.utc) - dt).days


# ---------------------------------------------------------------------------
# Tuổi tên miền: RDAP (tên miền quốc tế) → crt.sh (chứng chỉ đầu tiên, dùng cho .vn)
# ---------------------------------------------------------------------------
def rdap(domain: str) -> dict:
    def go():
        try:
            req = urllib.request.Request(f"https://rdap.org/domain/{domain}", headers={"Accept": "application/rdap+json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=4) as r:
                data = json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:120]}
        ev = {e.get("eventAction"): e.get("eventDate") for e in data.get("events", [])}
        reg = ev.get("registration")
        registrar = ""
        for ent in data.get("entities", []):
            if "registrar" in ent.get("roles", []):
                for item in (ent.get("vcardArray") or [None, []])[1]:
                    if item and item[0] == "fn":
                        registrar = item[3]
        out = {"ok": bool(reg), "source": "RDAP (rdap.org)", "registered": reg, "expires": ev.get("expiration"), "registrar": registrar}
        if reg:
            out["age_days"] = _days(datetime.fromisoformat(reg.replace("Z", "+00:00")))
        return out
    return _cached("rdap:" + domain, 86400, go)


def first_certificate(domain: str) -> dict:
    """Ngày chứng chỉ SSL đầu tiên được cấp cho tên miền (nhật ký Certificate Transparency – crt.sh)."""
    def go():
        try:
            req = urllib.request.Request(f"https://crt.sh/?q={urllib.parse.quote(domain)}&output=json", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=5) as r:
                rows = json.loads(r.read()[:3_000_000] or b"[]")
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:120]}
        dates = [row.get("not_before") for row in rows if row.get("not_before")]
        if not dates:
            return {"ok": False, "error": "chưa có chứng chỉ nào được ghi nhận"}
        first = min(dates)
        dt = datetime.fromisoformat(first).replace(tzinfo=timezone.utc)
        return {"ok": True, "source": "Nhật ký chứng chỉ SSL công khai (crt.sh)", "first_seen": first[:10], "age_days": _days(dt), "count": len(rows)}
    return _cached("crt:" + domain, 86400, go)


# ---------------------------------------------------------------------------
# Chứng chỉ SSL đang dùng
# ---------------------------------------------------------------------------
def tls_info(host: str) -> dict:
    def go():
        ctx = ssl.create_default_context()
        try:
            with socket.create_connection((host, 443), timeout=4) as sock, ctx.wrap_socket(sock, server_hostname=host) as ss:
                c = ss.getpeercert()
        except ssl.SSLCertVerificationError as e:
            return {"ok": False, "invalid": True, "error": f"Chứng chỉ không hợp lệ: {e.verify_message}"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:120]}
        issuer = dict(x[0] for x in c.get("issuer", []))
        subject = dict(x[0] for x in c.get("subject", []))
        nb = datetime.strptime(c["notBefore"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        na = datetime.strptime(c["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        return {"ok": True, "issuer": issuer.get("organizationName", issuer.get("commonName", "")),
                "subject": subject.get("organizationName") or subject.get("commonName", ""),
                "org_validated": "organizationName" in subject,
                "issued": nb.date().isoformat(), "issued_days": _days(nb), "expires": na.date().isoformat(),
                "san_count": len(c.get("subjectAltName", []))}
    return _cached("tls:" + host, 3600, go)


# ---------------------------------------------------------------------------
# Tải trang: chuyển hướng + nội dung
# ---------------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url: str) -> dict:
    chain, cur = [], url
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(6):
        u = urllib.parse.urlsplit(cur)
        if u.scheme not in ("http", "https") or (u.port not in (None, 80, 443)) or not u.hostname:
            return {"ok": False, "chain": chain, "error": "Chỉ hỗ trợ địa chỉ http/https thông thường."}
        problem = _host_problem(u.hostname)
        if problem:
            return {"ok": False, "chain": chain, "error": problem}
        try:
            req = urllib.request.Request(cur, headers={"User-Agent": UA, "Accept": "text/html,*/*", "Accept-Language": "vi,en"})
            r = opener.open(req, timeout=5)
            body = r.read(MAX_BYTES)
            chain.append({"url": cur, "status": r.status})
            ctype = r.headers.get("Content-Type", "")
            charset = (re.search(r"charset=([\w-]+)", ctype) or [None, "utf-8"])[1]
            return {"ok": True, "final_url": cur, "chain": chain, "html": body.decode(charset, errors="ignore"), "content_type": ctype}
        except urllib.error.HTTPError as e:
            chain.append({"url": cur, "status": e.code})
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                cur = urllib.parse.urljoin(cur, e.headers["Location"])
                continue
            return {"ok": False, "chain": chain, "error": f"Trang trả về lỗi {e.code}"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "chain": chain, "error": str(e)[:120]}
    return {"ok": False, "chain": chain, "error": "Chuyển hướng quá nhiều lần"}


TAG_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.S | re.I)


def page_text(html: str) -> str:
    t = TAG_RE.sub(" ", html)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", unescape(t)).strip()


def analyze_html(html: str, host: str) -> dict:
    low = html.lower()
    title = unescape((re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I) or [None, ""])[1]).strip()[:150]
    inputs = re.findall(r"<input[^>]*>", low)
    fields = []
    for i in inputs:
        typ = (re.search(r'type=["\']?([\w-]+)', i) or [None, "text"])[1]
        name = " ".join(re.findall(r'(?:name|id|placeholder|autocomplete)=["\']([^"\']+)', i))
        n = normalize_text(name)
        if typ == "password" or re.search(r"pass|mat khau|mat-khau", n):
            fields.append("mật khẩu")
        if re.search(r"\botp\b|ma xac (thuc|nhan)|one.?time|sms.?code", n):
            fields.append("mã OTP")
        if re.search(r"card|so the|cardnumber|cc-number|\bpan\b", n):
            fields.append("số thẻ")
        if re.search(r"cvv|cvc|cc-csc|security.?code", n):
            fields.append("CVV")
        if re.search(r"\bpin\b", n):
            fields.append("mã PIN")
        if re.search(r"cccd|cmnd|can cuoc|id.?number", n):
            fields.append("số CCCD")
    actions = re.findall(r"<form[^>]*action=[\"']([^\"']+)", low)
    ext_actions = [a for a in actions if a.startswith("http") and registrable(urllib.parse.urlsplit(a).hostname or "") != registrable(host)]
    text = page_text(html)
    norm = normalize_text(title + " " + text[:20000])
    brands = []
    for b, doms in BRANDS.items():
        if re.search(r"\b" + re.escape(b) + r"\b", norm) and not any(registrable(host) == registrable(d) for d in doms):
            brands.append((b, doms[0]))
    rule_hits = match_text_rules(text[:6000]) if text else []
    apk = bool(re.search(r"href=[\"'][^\"']+\.apk[\"']", low))
    return {"title": title, "sensitive_fields": sorted(set(fields)), "external_form": ext_actions[:3], "brands": brands[:3],
            "rule_hits": rule_hits, "apk": apk, "text_len": len(text), "text_sample": text[:400]}


def inspect(url: str) -> dict:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    d = registrable(host) if host else ""
    # chạy song song, tổng thời gian chờ tối đa ~7 giây; nguồn nào chưa trả lời thì ghi "không tra được"
    tasks = {"page": lambda: fetch(url)}
    if d and not d.endswith(".vn"):
        tasks["rdap"] = lambda: rdap(d)
    if d:
        tasks["crt"] = lambda: first_certificate(d)
    if host:
        tasks["tls"] = lambda: tls_info(host)
    res = net.parallel(tasks, budget=7)
    slow = {"ok": False, "error": "quá thời gian chờ"}
    age = res.get("rdap") or (slow if "rdap" in tasks else {"ok": False, "error": "Tên miền .vn chưa hỗ trợ RDAP công khai"})
    crt = res.get("crt") or {"ok": False}
    tls = res.get("tls") or {"ok": False}
    page = res.get("page") or {"ok": False, "chain": [], "error": "Trang phản hồi quá chậm (quá 7 giây)"}
    final_host = (urllib.parse.urlsplit(page.get("final_url") or url).hostname or host).lower()
    content = analyze_html(page["html"], final_host) if page.get("ok") and "html" in page.get("content_type", "html") else None
    return {"url": url, "host": host, "domain": d, "final_host": final_host, "age": age, "first_cert": crt, "tls": tls,
            "redirects": page.get("chain", []), "fetch_ok": page.get("ok", False), "fetch_error": page.get("error"), "content": content}


def evaluate(url: str) -> tuple[float, list[dict], list[str], dict]:
    """Chấm điểm từ kết quả inspect: (điểm, dấu hiệu, dấu hiệu an toàn, bảng thông tin quan sát)."""
    r = inspect(url)
    s, sig, safe, info = 0.0, [], [], {}
    d = r["domain"]
    official = any(d == registrable(x) for x in LEGIT_DOMAINS) or d.endswith("gov.vn")
    info["Tên miền"] = d or "—"
    age = r["age"]
    if age.get("ok"):
        info["Ngày đăng ký tên miền"] = f"{age['registered'][:10]} ({age['age_days']} ngày trước) – nguồn RDAP"
        if age.get("registrar"):
            info["Nhà đăng ký"] = age["registrar"]
        if age["age_days"] < 30:
            s = max(s, 0.65); sig.append({"message": f"Tên miền mới đăng ký {age['age_days']} ngày – trang lừa đảo thường dùng tên miền vừa tạo.", "evidence": age["registered"][:10], "crit": "suspicious_domain", "s": 3, "src": "RDAP (cơ quan đăng ký tên miền)"})
        elif age["age_days"] < 180:
            s = max(s, 0.4); sig.append({"message": f"Tên miền còn khá mới ({age['age_days']} ngày).", "evidence": age["registered"][:10], "crit": "suspicious_domain", "s": 2, "src": "RDAP (cơ quan đăng ký tên miền)"})
        elif age["age_days"] > 3 * 365:
            safe.append(f"Tên miền đã đăng ký hơn {age['age_days'] // 365} năm (tên miền lâu năm không đảm bảo an toàn, nhưng ít gặp ở trang lừa đảo ngắn hạn).")
    else:
        info["Ngày đăng ký tên miền"] = "Không tra được" + (" (tên miền .vn: tra tại tracuutenmien.gov.vn)" if d.endswith(".vn") else "")
    crt = r["first_cert"]
    if crt.get("ok"):
        info["Chứng chỉ SSL đầu tiên"] = f"{crt['first_seen']} ({crt['age_days']} ngày trước) – nguồn crt.sh"
        if not age.get("ok") and crt["age_days"] < 30:
            s = max(s, 0.55); sig.append({"message": f"Chứng chỉ SSL đầu tiên của tên miền mới được cấp {crt['age_days']} ngày trước – website có thể vừa được dựng.", "evidence": crt["first_seen"], "crit": "suspicious_domain", "s": 2, "src": "crt.sh (nhật ký chứng chỉ công khai)"})
    tls = r["tls"]
    if tls.get("ok"):
        info["Chứng chỉ SSL hiện tại"] = f"Cấp bởi {tls['issuer']} ngày {tls['issued']}, cho “{tls['subject']}”" + (" (có xác thực tổ chức)" if tls["org_validated"] else " (chỉ xác thực tên miền)")
        if tls["org_validated"]:
            safe.append(f"Chứng chỉ SSL ghi rõ tổ chức sở hữu: {tls['subject']}.")
    elif tls.get("invalid"):
        s = max(s, 0.5); sig.append({"message": "Chứng chỉ SSL không hợp lệ (hết hạn, tự ký hoặc sai tên miền).", "evidence": tls["error"], "crit": "suspicious_domain", "s": 2, "src": "Kết nối HTTPS trực tiếp"})
        info["Chứng chỉ SSL hiện tại"] = tls["error"]
    else:
        info["Chứng chỉ SSL hiện tại"] = "Không kết nối được cổng HTTPS"
    chain = r["redirects"]
    if len(chain) > 1:
        info["Chuyển hướng"] = " → ".join(c["url"] for c in chain)[:300]
        if registrable(r["final_host"]) != d:
            s = max(s, 0.45); sig.append({"message": f"Link chuyển hướng sang tên miền khác: {r['final_host']}.", "evidence": info["Chuyển hướng"][:150], "crit": "content_conflict", "s": 2, "src": "Truy cập trang trực tiếp"})
    c = r["content"]
    if c:
        info["Tiêu đề trang"] = c["title"] or "(không có)"
        if c["sensitive_fields"]:
            info["Ô nhập nhạy cảm"] = ", ".join(c["sensitive_fields"])
            if not official:
                bad = set(c["sensitive_fields"]) & {"mã OTP", "số thẻ", "CVV", "mã PIN"}
                s = max(s, 0.8 if bad else 0.45)
                sig.append({"message": f"Trang có ô yêu cầu nhập {', '.join(c['sensitive_fields'])} nhưng không phải tên miền chính thức đã biết.", "evidence": ", ".join(c["sensitive_fields"]), "crit": "sensitive_collection", "s": 4 if bad else 3, "src": "Nội dung trang (đọc trực tiếp)", "emergency": bool(bad or ("mật khẩu" in c["sensitive_fields"] and c["brands"]))})
        if c["brands"] and not official:
            b, real = c["brands"][0]
            s = max(s, 0.6 if not c["sensitive_fields"] else 0.85)
            sig.append({"message": f"Trang nhắc tới thương hiệu “{b}” nhưng tên miền không phải {real}.", "evidence": c["title"] or b, "crit": "brand_impersonation", "s": 3, "src": "Nội dung trang (đọc trực tiếp)"})
        if c["external_form"]:
            s = max(s, 0.5); sig.append({"message": "Biểu mẫu gửi dữ liệu sang tên miền khác.", "evidence": c["external_form"][0], "crit": "sensitive_collection", "s": 3, "src": "Nội dung trang (đọc trực tiếp)"})
        if c["apk"]:
            s = max(s, 0.7); sig.append({"message": "Trang mời tải file cài đặt .apk ngoài kho ứng dụng chính thức – thường chứa mã độc chiếm quyền điện thoại.", "evidence": ".apk", "crit": "content_conflict", "s": 3, "src": "Nội dung trang (đọc trực tiếp)"})
        codes = {h["code"] for h in c["rule_hits"]}
        if codes & {"prize", "investment", "job_scam", "fee_first", "pay_to_receive", "loan"}:
            s = max(s, 0.45); sig.append({"message": "Nội dung trang có lời mời trúng thưởng / đầu tư / việc làm / vay kèm phí.", "evidence": "; ".join(h["evidence"] for h in c["rule_hits"][:3]), "crit": "content_conflict", "s": 2, "src": "Nội dung trang (đọc trực tiếp)"})
    else:
        info["Nội dung trang"] = "Không đọc được: " + (r.get("fetch_error") or "không phải trang HTML")
    info["_official"] = official
    # Bản ghi đặc trưng theo đặc tả bộ dữ liệu (docs/DATASET_WEBSITE.md); None = không tra được
    info["_features"] = {
        "domain": d,
        "ssl_status": "valid_org" if tls.get("ok") and tls.get("org_validated") else "valid" if tls.get("ok")
                      else "invalid" if tls.get("invalid") else "no_https",
        "domain_age": age.get("age_days") if age.get("ok") else None,
        "first_cert_age": crt.get("age_days") if crt.get("ok") else None,
        "redirect_count": max(0, len(chain) - 1) if r.get("fetch_ok") or chain else None,
        "cross_domain_redirect": bool(len(chain) > 1 and registrable(r["final_host"]) != d) if chain else None,
        "form_detected": (bool(c["sensitive_fields"]) or bool(c["external_form"])) if c else None,
        "sensitive_fields": list(c["sensitive_fields"]) if c else None,
        "brand_mentioned": (c["brands"][0][0] if c["brands"] else "") if c else None,
        "official_domain_match": official,
    }
    info["_content_read"] = bool(c)
    info["_age_ok"] = bool(age.get("ok"))
    if official:
        safe.append("Tên miền nằm trong danh sách tên miền chính thức đã biết.")
        s = min(s, 0.2)
    return s, sig, safe, info
