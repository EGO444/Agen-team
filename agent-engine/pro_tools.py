import html
import re
from typing import Any, Dict, List
from urllib.parse import unquote
import httpx


async def web_search(query: str, max_results: int = 6) -> Dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": False, "output": "ไม่ได้ระบุคำค้นหา"}
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
    results: List[str] = []
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data={"q": q})
            body = resp.text if resp.status_code < 400 else ""
            blocks = re.findall(
                r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>[\s\S]*?(?:class="result__snippet"[^>]*>([\s\S]*?)</a>)?',
                body,
            )
            for href, title_html, snip_html in blocks[:max_results]:
                title = html.unescape(re.sub(r"<[^>]+>", "", title_html)).strip()
                snip = html.unescape(re.sub(r"<[^>]+>", "", snip_html or "")).strip()
                m_uddg = re.search(r"uddg=([^&]+)", href)
                clean_url = unquote(m_uddg.group(1)) if m_uddg else href
                results.append(f"- [{title}]({clean_url})\n  {snip}")

            if not results:
                resp2 = await client.post("https://lite.duckduckgo.com/lite/", data={"q": q})
                if resp2.status_code < 400:
                    links = re.findall(r'<a[^>]*class=["\']result-link["\'][^>]*href=["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>', resp2.text)
                    for href, title_html in links[:max_results]:
                        title = html.unescape(re.sub(r"<[^>]+>", "", title_html)).strip()
                        m_uddg = re.search(r"uddg=([^&]+)", href)
                        clean_url = unquote(m_uddg.group(1)) if m_uddg else href
                        results.append(f"- [{title}]({clean_url})")

        if not results:
            return {"ok": True, "output": "ไม่พบผลลัพธ์ที่ตรงกับคำค้นหา"}
        return {"ok": True, "output": "\n".join(results)}
    except Exception as e:
        return {"ok": False, "output": f"ค้นหาเว็บไม่สำเร็จ: {e}"}


async def web_fetch(url: str) -> Dict[str, Any]:
    target = (url or "").strip()
    if not (target.startswith("http://") or target.startswith("https://")):
        return {"ok": False, "output": "URL ต้องขึ้นต้นด้วย http:// หรือ https://"}
    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
        ) as client:
            resp = await client.get(target)
            if resp.status_code >= 400:
                return {"ok": False, "output": f"โหลดหน้าเว็บไม่สำเร็จ ({resp.status_code})"}
            raw = resp.text
        cleaned = re.sub(r"<(script|style|noscript)[^>]*>[\s\S]*?</\1>", " ", raw, flags=re.I)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = html.unescape(re.sub(r"\s+", " ", cleaned)).strip()
        return {"ok": True, "output": cleaned[:6000] or "(ไม่มีข้อความในหน้าเว็บ)"}
    except Exception as e:
        return {"ok": False, "output": f"อ่านหน้าเว็บไม่สำเร็จ: {e}"}
