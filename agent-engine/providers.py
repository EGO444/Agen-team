import asyncio
import json
import random
import re
from typing import Any, Dict
import httpx


class RateLimitError(Exception):
    def __init__(self, message: str, retry_after: int = 45):
        super().__init__(message)
        self.retry_after = max(5, retry_after)


class ProviderError(Exception):
    pass


def _extract_retry_after(headers: httpx.Headers, default: int = 45) -> int:
    for key in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset"):
        val = headers.get(key)
        if val:
            m = re.search(r"(\d+)", str(val))
            if m:
                num = int(m.group(1))
                if 1 <= num <= 3600:
                    return num
    return default


def _parse_json_response(raw_text: str) -> Dict[str, Any]:
    """Extract structured JSON if returned; otherwise extract fenced code for Artifact."""
    text = raw_text.strip()
    if "```json" in text:
        try:
            block = text.split("```json", 1)[1].split("```", 1)[0].strip()
            return json.loads(block)
        except Exception:
            pass
    if text.startswith("{") and text.endswith("}"):
        try:
            return json.loads(text)
        except Exception:
            pass

    m_rep = re.search(r'"reply"\s*:\s*"((?:\\.|[^"\\])*)"', text, re.DOTALL)
    if m_rep:
        clean_reply = m_rep.group(1).replace("\\n", "\n").replace('\\"', '"')
        return {
            "reply": clean_reply,
            "handoff_summary": clean_reply[:300],
            "artifact_title": "",
            "artifact_code": "",
            "checklist_done": [],
        }

    artifact_title = ""
    artifact_code = ""
    code_match = re.search(r"```([a-zA-Z0-9_-]*)\n([\s\S]*?)```", text)
    if code_match:
        lang = code_match.group(1).strip() or "txt"
        ext = {"python": "py", "javascript": "js", "typescript": "ts"}.get(lang, lang)
        artifact_title = f"artifact.{ext}"
        artifact_code = code_match.group(2).strip()

    return {
        "reply": raw_text,
        "handoff_summary": raw_text[:300],
        "artifact_title": artifact_title,
        "artifact_code": artifact_code,
        "checklist_done": [],
    }


def _is_local_url(base_url: str) -> bool:
    low = (base_url or "").lower()
    return any(h in low for h in ("localhost", "127.0.0.1", "11434"))


async def call_agent(
    agent_cfg: Dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    demo_mode: bool = True,
    image_path: str = "",
) -> Dict[str, Any]:
    """Call the configured AI provider or run built-in demo simulation."""
    cfg = dict(agent_cfg)
    agent_id = cfg["id"]
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "").strip()
    is_local = _is_local_url(base_url)

    if api_key.startswith("sk-or-v1-") and not base_url:
        base_url = "https://openrouter.ai/api/v1"
        cfg["base_url"] = base_url
        if not cfg.get("model"):
            cfg["model"] = "openrouter/free"

    if demo_mode or (not api_key and not is_local):
        await asyncio.sleep(1.0)
        if demo_mode and random.random() < 0.35:
            raise RateLimitError(f"{cfg['name']} ติดลิมิตจำลอง (429)", retry_after=20)

        low_p = user_prompt.strip().lower()
        is_greeting = any(g in low_p for g in ["สวัสดี", "หวัดดี", "ดีครับ", "hello", "hi"]) and len(low_p) < 25
        if is_greeting:
            return {
                "reply": "สวัสดีครับ มีอะไรให้ช่วยครับ?",
                "handoff_summary": "",
                "artifact_title": "",
                "artifact_code": "",
                "checklist_done": [],
            }
        return {
            "reply": f"[{cfg['name']} · Demo] ตอบสำหรับ: \"{user_prompt[:80]}\" (ปิดโหมดจำลองใน KEYS เพื่อใช้ AI จริง)",
            "handoff_summary": user_prompt[:80],
            "artifact_title": "",
            "artifact_code": "",
            "checklist_done": [],
        }

    if is_local:
        cfg["api_key"] = api_key or "ollama"
        return await _call_openai_api(cfg, system_prompt, user_prompt, image_path=image_path)
    if agent_id in ("studio", "gemini") and (not base_url or "googleapis.com" in base_url):
        return await _call_gemini_api(cfg, system_prompt, user_prompt, image_path=image_path)
    if agent_id == "claude" and (not base_url or "anthropic.com" in base_url):
        return await _call_anthropic_api(cfg, system_prompt, user_prompt, image_path=image_path)
    return await _call_openai_api(cfg, system_prompt, user_prompt, image_path=image_path)


async def test_agent_connection(agent_cfg: Dict[str, Any]) -> Dict[str, Any]:
    api_key = (agent_cfg.get("api_key") or "").strip()
    base_url = (agent_cfg.get("base_url") or "").strip()
    if not api_key and not _is_local_url(base_url):
        return {"ok": False, "message": "ยังไม่ได้ใส่ API Key"}
    try:
        res = await call_agent(
            agent_cfg,
            "Reply with JSON: {\"reply\": \"OK\"}",
            "Say OK",
            demo_mode=False,
        )
        return {"ok": True, "message": f"เชื่อมต่อสำเร็จ ({res.get('reply', 'OK')[:40]})"}
    except RateLimitError as e:
        return {"ok": False, "message": f"Key ใช้ได้ แต่ติดลิมิต 429 (รอ {e.retry_after}s)"}
    except Exception as e:
        return {"ok": False, "message": str(e)[:120]}


def _read_image_b64(image_path: str) -> str:
    import base64
    import os
    if not image_path or not os.path.isfile(image_path):
        return ""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


async def _call_gemini_api(
    cfg: Dict[str, Any], system_prompt: str, user_prompt: str, image_path: str = ""
) -> Dict[str, Any]:
    model = cfg.get("model") or ("gemini-3.5-flash-lite" if cfg["id"] == "studio" else "gemini-3.8-flash")
    base = cfg.get("base_url") or "https://generativelanguage.googleapis.com/v1beta"
    url = f"{base.rstrip('/')}/models/{model}:generateContent?key={cfg['api_key']}"

    user_parts = [{"text": user_prompt}]
    b64 = _read_image_b64(image_path)
    if b64:
        user_parts.append({"inline_data": {"mime_type": "image/png", "data": b64}})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": user_parts}],
        "generationConfig": {"temperature": 0.4},
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code == 429 or "RESOURCE_EXHAUSTED" in resp.text:
            retry = _extract_retry_after(resp.headers, 45)
            raise RateLimitError("Gemini / AI Studio rate limit (429)", retry_after=retry)
        if resp.status_code >= 400:
            raise ProviderError(f"Gemini error {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_json_response(text)


async def _call_openai_api(
    cfg: Dict[str, Any], system_prompt: str, user_prompt: str, image_path: str = ""
) -> Dict[str, Any]:
    default_model = "gpt-4o-mini" if cfg["id"] == "gpt" else "anthropic/claude-3.5-sonnet"
    model = cfg.get("model") or default_model
    base = cfg.get("base_url") or "https://api.openai.com/v1"
    url = f"{base.rstrip('/')}/chat/completions"

    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    b64 = _read_image_b64(image_path)
    user_content = (
        [
            {"type": "text", "text": user_prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]
        if b64
        else user_prompt
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.4,
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code == 429 or "rate_limit" in resp.text.lower():
            retry = _extract_retry_after(resp.headers, 60)
            raise RateLimitError("OpenAI-compatible rate limit (429)", retry_after=retry)
        if resp.status_code >= 400:
            raise ProviderError(f"API error {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        return _parse_json_response(text)


async def _call_anthropic_api(
    cfg: Dict[str, Any], system_prompt: str, user_prompt: str, image_path: str = ""
) -> Dict[str, Any]:
    model = cfg.get("model") or "claude-3-5-sonnet-latest"
    base = cfg.get("base_url") or "https://api.anthropic.com/v1"
    url = f"{base.rstrip('/')}/messages"

    headers = {
        "x-api-key": cfg["api_key"],
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    b64 = _read_image_b64(image_path)
    user_content = (
        [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
            {"type": "text", "text": user_prompt},
        ]
        if b64
        else user_prompt
    )
    payload = {
        "model": model,
        "max_tokens": 4096,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_content}],
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code == 429 or "rate_limit" in resp.text.lower():
            retry = _extract_retry_after(resp.headers, 60)
            raise RateLimitError("Claude rate limit (429)", retry_after=retry)
        if resp.status_code >= 400:
            raise ProviderError(f"Claude error {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        text = data["content"][0]["text"]
        return _parse_json_response(text)


async def generate_image_gemini(api_key: str, prompt: str) -> Dict[str, Any]:
    import base64
    import os
    import subprocess
    import sys
    import time as _time
    from urllib.parse import quote

    is_cloud = os.environ.get("CLOUD_MODE", "false").lower() == "true"
    img_dir = "/tmp/agen_images"
    os.makedirs(img_dir, exist_ok=True)
    filename = f"agen_image_{int(_time.time())}.png"
    out_path = os.path.join(img_dir, filename)

    def _save_and_open(raw_bytes: bytes, mdl_name: str) -> Dict[str, Any]:
        with open(out_path, "wb") as f:
            f.write(raw_bytes)
        if not is_cloud and sys.platform == "darwin":
            try:
                desk = os.path.join(os.path.expanduser("~/Desktop"), filename)
                with open(desk, "wb") as df:
                    df.write(raw_bytes)
                subprocess.Popen(["open", desk])
            except Exception:
                pass
        return {"ok": True, "path": out_path, "filename": filename, "model": mdl_name}

    models_to_try = ["gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"] if api_key else []
    last_err = ""
    async with httpx.AsyncClient(timeout=35.0, follow_redirects=True) as client:
        for mdl in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
            }
            try:
                resp = await client.post(url, json=payload)
                if resp.status_code >= 400:
                    last_err = f"{mdl} ({resp.status_code}): {resp.text[:120]}"
                    continue
                data = resp.json()
                parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                for part in parts:
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        return _save_and_open(base64.b64decode(inline["data"]), mdl)
            except Exception as e:
                last_err = str(e)

        try:
            poll_url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?width=768&height=768&nologo=true"
            resp_p = await client.get(poll_url)
            if resp_p.status_code == 200 and len(resp_p.content) > 1000:
                return _save_and_open(resp_p.content, "pollinations-free")
            last_err = f"Pollinations ({resp_p.status_code})"
        except Exception as e:
            last_err = str(e)

        try:
            horde_headers = {"apikey": "0000000000", "Client-Agent": "AgenTeam:1.0:macos"}
            horde_payload = {
                "prompt": prompt,
                "params": {"width": 512, "height": 512, "steps": 20, "n": 1},
            }
            start_r = await client.post(
                "https://stablehorde.net/api/v2/generate/async",
                headers=horde_headers,
                json=horde_payload,
            )
            if start_r.status_code < 400:
                job_id = start_r.json().get("id")
                if job_id:
                    for _ in range(14):
                        await asyncio.sleep(2.0)
                        st_r = await client.get(
                            f"https://stablehorde.net/api/v2/generate/status/{job_id}",
                            headers=horde_headers,
                        )
                        if st_r.status_code < 400:
                            st_data = st_r.json()
                            if st_data.get("done") and st_data.get("generations"):
                                img_val = st_data["generations"][0].get("img", "")
                                if img_val.startswith("http"):
                                    img_resp = await client.get(img_val)
                                    img_bytes = img_resp.content
                                else:
                                    img_bytes = base64.b64decode(img_val)
                                if len(img_bytes) > 1000:
                                    return _save_and_open(img_bytes, "ai-horde-free")
                                break
                    last_err = "AI Horde ใช้เวลานานเกินกำหนด"
        except Exception as e:
            last_err = str(e)

    return {"ok": False, "error": last_err or "สร้างภาพไม่สำเร็จ"}
