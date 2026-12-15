"""
Phân tích email từ header gốc hoặc file .eml: SPF / DKIM / DMARC, độ nhất quán người gửi, link trong thư.

Nguồn đối chiếu (theo thứ tự tin cậy):
  1. Header "Authentication-Results" / "Received-SPF" do MÁY CHỦ NHẬN thư ghi lại (Gmail, Outlook...).
  2. Tra DNS trực tiếp: bản ghi SPF (TXT v=spf1) và DMARC (TXT tại _dmarc.<tên miền>).
  3. Tự kiểm chữ ký DKIM bằng dkimpy khi có đủ thư gốc (.eml) – cần tra khóa công khai qua DNS.
Không tra được thì ghi "không tra được", không suy đoán.
"""
from __future__ import annotations

import html as htmlmod
import re
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr

from . import net
from .risk_engine import now_iso

AUTH_RE = re.compile(r"\b(spf|dkim|dmarc|arc)\s*=\s*([a-z]+)", re.I)


def _domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].lower().strip(" >") if "@" in addr else ""


def _org(d: str) -> str:
    parts = d.split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "edu", "gov", "co") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


_dns_ok: list = []


def dns_works() -> bool:
    """Kiểm tra DNS có hoạt động thật không (một số mạng trả NXDOMAIN cho mọi tên miền) – tránh kết luận sai."""
    if not _dns_ok:
        try:
            import dns.resolver
            dns.resolver.resolve("google.com", "A", lifetime=2)
            _dns_ok.append(True)
        except Exception:  # noqa: BLE001
            _dns_ok.append(False)
    return _dns_ok[0]


def dns_txt(name: str) -> tuple[bool, list[str], str]:
    try:
        import dns.resolver
        ans = dns.resolver.resolve(name, "TXT", lifetime=2)
        return True, [b"".join(r.strings).decode("utf-8", "ignore") for r in ans], ""
    except Exception as e:  # noqa: BLE001
        kind = type(e).__name__
        if kind in ("NXDOMAIN", "NoAnswer") and dns_works():
            return True, [], kind
        return False, [], kind


def dns_has_mail(domain: str) -> tuple[bool | None, str]:
    return net.cached("mx:" + domain, 3600, lambda: _dns_has_mail(domain), ok=lambda r: r[0] is not None)


def _dns_has_mail(domain: str) -> tuple[bool | None, str]:
    try:
        import dns.resolver
        try:
            dns.resolver.resolve(domain, "MX", lifetime=2)
            return True, "có bản ghi MX"
        except (dns.resolver.NoAnswer,):
            dns.resolver.resolve(domain, "A", lifetime=2)
            return True, "không có MX nhưng có bản ghi A"
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ == "NXDOMAIN" and dns_works():
            return False, "tên miền không tồn tại (NXDOMAIN)"
        return None, f"không tra được DNS ({type(e).__name__})"


def parse(raw: bytes) -> dict:
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    frm_name, frm = parseaddr(str(msg.get("From", "")))
    reply = [a for _, a in getaddresses([str(x) for x in msg.get_all("Reply-To", [])])]
    rpath = parseaddr(str(msg.get("Return-Path", "")))[1]
    auth_headers = [str(x) for x in msg.get_all("Authentication-Results", [])]
    rspf = [str(x) for x in msg.get_all("Received-SPF", [])]
    dkim_sigs = [str(x) for x in msg.get_all("DKIM-Signature", [])]
    body_text, html_links = "", []
    has_body = False
    try:
        if msg.is_multipart() or msg.get_payload():
            part = msg.get_body(preferencelist=("plain", "html"))
            if part is not None:
                content = part.get_content()
                has_body = bool(content.strip())
                if part.get_content_type() == "text/html":
                    html_links = re.findall(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", content, re.I | re.S)
                    content = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", content, flags=re.S | re.I)
                    content = htmlmod.unescape(re.sub(r"<[^>]+>", " ", content))
                body_text = re.sub(r"\s+\n", "\n", content).strip()
    except Exception:  # noqa: BLE001
        pass
    results: dict[str, str] = {}
    for h in auth_headers[:1]:  # header trên cùng = máy chủ nhận cuối cùng (đáng tin nhất)
        for mech, val in AUTH_RE.findall(h):
            results.setdefault(mech.lower(), val.lower())
    if "spf" not in results and rspf:
        results["spf"] = rspf[0].split()[0].lower()
    dkim_d = [m.group(1).lower() for s in dkim_sigs for m in [re.search(r"\bd=([^;\s]+)", s)] if m]
    mailfrom = ""
    m = re.search(r"smtp\.mailfrom=([^;\s]+)", " ".join(auth_headers[:1]))
    if m:
        mailfrom = _domain(m.group(1)) or m.group(1).lower()
    hdr_dkim = re.search(r"header\.(?:d|i)=@?([^;\s]+)", " ".join(auth_headers[:1]))
    return {"msg": msg, "from_name": frm_name, "from": frm.lower(), "from_domain": _domain(frm), "reply_to": reply,
            "return_path": rpath.lower(), "subject": str(msg.get("Subject", "")), "auth": results, "auth_raw": auth_headers[:1],
            "dkim_domains": dkim_d, "mailfrom_domain": mailfrom or _domain(rpath),
            "dkim_header_domain": hdr_dkim.group(1).lower().lstrip("@") if hdr_dkim else "",
            "received_count": len(msg.get_all("Received", [])), "body": body_text, "has_body": has_body, "html_links": html_links}


def verify_dkim(raw: bytes) -> tuple[str, str]:
    try:
        import dkim
    except ImportError:
        return "unknown", "chưa cài dkimpy"
    try:
        ok = dkim.verify(raw, timeout=3)
        return ("pass", "chữ ký DKIM hợp lệ (tự kiểm)") if ok else ("fail", "chữ ký DKIM không khớp hoặc không tra được khóa")
    except Exception as e:  # noqa: BLE001
        return "unknown", f"không kiểm được ({type(e).__name__})"


def dns_policy(domain: str) -> dict:
    return net.cached("pol:" + domain, 3600, lambda: _dns_policy(domain), ok=lambda r: r["spf_ok"] and r["dmarc_ok"])


def _dns_policy(domain: str) -> dict:
    out = {"checked_at": now_iso()}
    dns_works()
    par = net.parallel({"spf": lambda: dns_txt(domain), "dmarc": lambda: dns_txt("_dmarc." + _org(domain))}, budget=3)
    ok, txt, err = par["spf"] or (False, [], "Timeout")
    spf = [t for t in txt if t.lower().startswith("v=spf1")]
    out["spf"] = spf[0] if spf else ("không tìm thấy bản ghi SPF" if ok else f"không tra được ({err})")
    out["spf_ok"] = ok
    ok2, txt2, err2 = par["dmarc"] or (False, [], "Timeout")
    dm = [t for t in txt2 if t.lower().startswith("v=dmarc1")]
    out["dmarc"] = dm[0] if dm else ("không tìm thấy bản ghi DMARC" if ok2 else f"không tra được ({err2})")
    out["dmarc_ok"] = ok2
    pol = re.search(r"\bp=(\w+)", dm[0]) if dm else None
    out["dmarc_policy"] = pol.group(1).lower() if pol else ""
    return out


def aligned(a: str, b: str) -> bool:
    return bool(a and b) and _org(a) == _org(b)
