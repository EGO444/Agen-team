import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import time
from typing import List, Optional
import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from orchestrator import Orchestrator
from state_store import StateStore

app = FastAPI(title="Agen 4-AI Orchestrator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

CLOUD_MODE = os.environ.get("CLOUD_MODE", "false").lower() == "true"
store = StateStore()
orchestrator = Orchestrator(store)
_tunnel_proc: Optional[subprocess.Popen] = None
_scheduler_task: Optional[asyncio.Task] = None


def _get_auth_secret() -> str:
    env_sec = os.environ.get("AGEN_AUTH_SECRET", "").strip()
    if env_sec:
        return env_sec
    sec = store.get_setting("auth_secret", "")
    if not sec:
        sec = secrets.token_hex(32)
        store.set_setting("auth_secret", sec)
    return sec


def _create_token(user_id: int, email: str) -> str:
    payload = json.dumps(
        {"uid": user_id, "email": email, "exp": int(time.time()) + 86400 * 30}
    ).encode("utf-8")
    b64 = base64.urlsafe_b64encode(payload).decode("utf-8").rstrip("=")
    sig = hmac.new(_get_auth_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _decode_token(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        b64, sig = parts
        expected = hmac.new(
            _get_auth_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        pad = "=" * ((4 - len(b64) % 4) % 4)
        data = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        if data.get("exp", 0) < time.time():
            return None
        return data
    except Exception:
        return None


def _get_user_id(request: Request, required: bool = False) -> int:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        data = _decode_token(token)
        if data and data.get("uid"):
            return int(data["uid"])
        if required or CLOUD_MODE:
            raise HTTPException(status_code=401, detail="Session หมดอายุ กรุณาเข้าสู่ระบบใหม่")
    if required or CLOUD_MODE:
        raise HTTPException(status_code=401, detail="กรุณาเข้าสู่ระบบด้วยอีเมลก่อนใช้งาน")
    return 0


class AuthReq(BaseModel):
    email: str
    password: str


class CreateProjectReq(BaseModel):
    title: str = "โปรเจกต์ใหม่"


class RunTaskReq(BaseModel):
    prompt: str
    preferred_agent: str = "auto"
    client_platform: str = "desktop"


class AgentKeyItem(BaseModel):
    id: str
    api_key: str = ""
    base_url: str = ""
    model: str = ""


class SaveSettingsReq(BaseModel):
    demo_mode: bool = True
    agents: List[AgentKeyItem]


class MemoryReq(BaseModel):
    content: str


class ScheduleReq(BaseModel):
    title: str
    prompt: str
    interval_minutes: int = 60


class LineConfigReq(BaseModel):
    channel_secret: str = ""
    channel_access_token: str = ""
    user_id: str = ""


@app.get("/health")
def health():
    return {"ok": True, "cloud_mode": CLOUD_MODE, "time": time.time()}


@app.post("/auth/register")
def auth_register(req: AuthReq):
    try:
        user = store.register_user(req.email, req.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    token = _create_token(user["id"], user["email"])
    return {"token": token, "user": user}


@app.post("/auth/login")
def auth_login(req: AuthReq):
    user = store.verify_user(req.email, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="อีเมลหรือรหัสผ่านไม่ถูกต้อง")
    token = _create_token(user["id"], user["email"])
    return {"token": token, "user": user}


@app.get("/auth/me")
def auth_me(request: Request):
    uid = _get_user_id(request, required=True)
    user = store.get_user_by_id(uid)
    if not user:
        raise HTTPException(status_code=404, detail="ไม่พบบัญชีผู้ใช้")
    return {"user": user}


@app.get("/images/{filename}")
def get_generated_image(filename: str):
    safe_name = os.path.basename(filename)
    if safe_name != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    for folder in ("/tmp/agen_images", os.path.expanduser("~/Desktop")):
        path = os.path.join(folder, safe_name)
        if os.path.isfile(path):
            return FileResponse(path)
    raise HTTPException(status_code=404, detail="Image not found")


@app.get("/agents")
def list_agents(request: Request):
    uid = _get_user_id(request)
    return {
        "demo_mode": store.get_setting("demo_mode", "true", user_id=uid).lower() == "true",
        "agents": store.get_agents(include_keys=False, user_id=uid),
    }


@app.get("/settings")
def get_settings(request: Request):
    uid = _get_user_id(request)
    return {
        "demo_mode": store.get_setting("demo_mode", "true", user_id=uid).lower() == "true",
        "agents": store.get_agents(include_keys=True, user_id=uid),
    }


@app.post("/settings")
def save_settings(req: SaveSettingsReq, request: Request):
    uid = _get_user_id(request)
    store.set_setting("demo_mode", "true" if req.demo_mode else "false", user_id=uid)
    for ag in req.agents:
        store.update_agent_config(ag.id, ag.api_key, ag.base_url, ag.model, user_id=uid)
    return {"ok": True}


@app.post("/agents/{agent_id}/simulate-limit")
def simulate_limit(agent_id: str, request: Request, seconds: int = 20):
    uid = _get_user_id(request)
    store.set_agent_status(agent_id, "COOLDOWN", time.time() + seconds, "Simulated 429", user_id=uid)
    return {"ok": True, "agent_id": agent_id, "cooldown": seconds}


async def _scheduler_loop():
    while True:
        try:
            await asyncio.sleep(30)
            now = time.time()
            schedules = store.list_schedules()
            for s in schedules:
                if not s.get("enabled"):
                    continue
                interval_sec = max(60, int(s.get("interval_minutes", 60)) * 60)
                if now - float(s.get("last_run_at") or 0) >= interval_sec:
                    store.mark_schedule_ran(s["id"])
                    uid = int(s.get("user_id") or 0)
                    projects = store.list_projects(user_id=uid)
                    pid = projects[0]["id"] if projects else store.create_project("Scheduled Tasks", user_id=uid)["id"]
                    orchestrator.start_task(pid, f"[Scheduled: {s['title']}] {s['prompt']}", "auto", "desktop", uid)
        except asyncio.CancelledError:
            break
        except Exception:
            pass


@app.on_event("startup")
async def on_startup():
    global _scheduler_task
    for ag in store.get_agents():
        if ag.get("status") == "WORKING":
            store.set_agent_status(ag["id"], "READY", 0, "")
    with store._conn() as conn:
        conn.execute("UPDATE user_agents SET status = 'READY', cooldown_until = 0, last_error = '' WHERE status = 'WORKING'")
    orchestrator.resume_pending_projects()
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())


@app.post("/agents/{agent_id}/test")
async def test_agent(agent_id: str, request: Request):
    from providers import test_agent_connection

    uid = _get_user_id(request)
    cfg = store.get_agent_raw(agent_id, user_id=uid)
    if not cfg:
        raise HTTPException(status_code=404, detail="Agent not found")
    return await test_agent_connection(cfg)


@app.post("/agents/{agent_id}/reset")
def reset_agent(agent_id: str, request: Request):
    uid = _get_user_id(request)
    store.set_agent_status(agent_id, "READY", 0, "", user_id=uid)
    return {"ok": True}


@app.get("/projects")
def list_projects(request: Request):
    uid = _get_user_id(request)
    return {"projects": store.list_projects(user_id=uid)}


@app.post("/projects")
def create_project(req: CreateProjectReq, request: Request):
    uid = _get_user_id(request)
    proj = store.create_project(req.title, user_id=uid)
    return {"project": proj}


@app.get("/projects/{project_id}")
def get_project(project_id: int, request: Request):
    uid = _get_user_id(request)
    proj = store.get_project(project_id, user_id=uid)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"project": proj}


@app.post("/projects/{project_id}/run")
async def run_task(project_id: int, req: RunTaskReq, request: Request):
    uid = _get_user_id(request)
    proj = store.get_project(project_id, user_id=uid)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    orchestrator.start_task(
        project_id,
        req.prompt,
        req.preferred_agent,
        client_platform=req.client_platform,
        user_id=uid,
    )
    return {"ok": True, "status": "started"}


@app.patch("/projects/{project_id}")
def rename_project(project_id: int, req: CreateProjectReq, request: Request):
    uid = _get_user_id(request)
    store.rename_project(project_id, req.title, user_id=uid)
    return {"ok": True}


@app.delete("/projects/{project_id}")
def delete_project(project_id: int, request: Request):
    uid = _get_user_id(request)
    store.delete_project(project_id, user_id=uid)
    return {"ok": True}


class PluginReq(BaseModel):
    name: str
    description: str
    plugin_type: str = "prompt_skill"
    endpoint_or_cmd: str = ""


class TogglePluginReq(BaseModel):
    enabled: bool


@app.get("/plugins")
def list_plugins():
    return {"plugins": store.list_plugins()}


@app.post("/plugins")
def add_plugin(req: PluginReq):
    plugin = store.add_plugin(req.name, req.description, req.plugin_type, req.endpoint_or_cmd)
    return {"plugin": plugin}


@app.patch("/plugins/{plugin_id}/toggle")
def toggle_plugin(plugin_id: int, req: TogglePluginReq):
    store.toggle_plugin(plugin_id, req.enabled)
    return {"ok": True}


@app.delete("/plugins/{plugin_id}")
def delete_plugin(plugin_id: int):
    store.delete_plugin(plugin_id)
    return {"ok": True}


@app.get("/memories")
def list_memories(request: Request):
    uid = _get_user_id(request)
    return {"memories": store.list_memories(user_id=uid)}


@app.post("/memories")
def add_memory(req: MemoryReq, request: Request):
    uid = _get_user_id(request)
    return {"memory": store.add_memory(req.content, user_id=uid)}


@app.delete("/memories/{memory_id}")
def delete_memory(memory_id: int, request: Request):
    uid = _get_user_id(request)
    store.delete_memory(memory_id, user_id=uid)
    return {"ok": True}


@app.get("/schedules")
def list_schedules(request: Request):
    uid = _get_user_id(request)
    return {"schedules": store.list_schedules(user_id=uid)}


@app.post("/schedules")
def add_schedule(req: ScheduleReq, request: Request):
    uid = _get_user_id(request)
    return {"schedule": store.add_schedule(req.title, req.prompt, req.interval_minutes, user_id=uid)}


@app.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, request: Request):
    uid = _get_user_id(request)
    store.delete_schedule(schedule_id, user_id=uid)
    return {"ok": True}


@app.get("/line/config")
def get_line_config():
    running = _tunnel_proc is not None and _tunnel_proc.poll() is None
    return {
        "channel_secret": store.get_setting("line_channel_secret", ""),
        "channel_access_token": store.get_setting("line_channel_access_token", ""),
        "user_id": store.get_setting("line_user_id", ""),
        "tunnel_url": store.get_setting("line_tunnel_url", "") if running else "",
        "tunnel_running": running,
    }


@app.post("/line/config")
def save_line_config(req: LineConfigReq):
    if req.channel_secret.strip():
        store.set_setting("line_channel_secret", req.channel_secret.strip())
    if req.channel_access_token.strip():
        store.set_setting("line_channel_access_token", req.channel_access_token.strip())
    if req.user_id.strip():
        store.set_setting("line_user_id", req.user_id.strip())
    return {"ok": True}


async def _handle_line_event(text: str, reply_token: str, user_id: str):
    token = store.get_setting("line_channel_access_token", "").strip()
    if not token:
        return
    projects = store.list_projects()
    line_proj = next((p for p in projects if p["title"] == "LINE Bot Chat"), None)
    if not line_proj:
        line_proj = store.create_project("LINE Bot Chat")
    pid = line_proj["id"]
    store.add_message(pid, "user", f"[LINE] {text}")
    reply_text = await orchestrator._run_loop(pid, text, "auto")
    clean_reply = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", reply_text or "").strip()[:4500] or "ดำเนินการเรียบร้อยครับ"

    async with httpx.AsyncClient(timeout=15.0) as client:
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        resp = await client.post(
            "https://api.line.me/v2/bot/message/reply",
            headers=headers,
            json={"replyToken": reply_token, "messages": [{"type": "text", "text": clean_reply}]},
        )
        if resp.status_code >= 400 and user_id:
            await client.post(
                "https://api.line.me/v2/bot/message/push",
                headers=headers,
                json={"to": user_id, "messages": [{"type": "text", "text": clean_reply}]},
            )


@app.post("/line/webhook")
async def line_webhook(request: Request):
    body = await request.body()
    secret = store.get_setting("line_channel_secret", "").strip()
    if secret:
        sig = request.headers.get("x-line-signature", "")
        expected = base64.b64encode(
            hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
        ).decode("utf-8")
        if not hmac.compare_digest(sig, expected):
            raise HTTPException(status_code=403, detail="Invalid LINE signature")

    data = json.loads(body.decode("utf-8") or "{}")
    for ev in data.get("events", []):
        if ev.get("type") == "message" and ev.get("message", {}).get("type") == "text":
            uid = ev.get("source", {}).get("userId", "")
            if uid:
                store.set_setting("line_user_id", uid)
            text = ev["message"]["text"]
            reply_token = ev.get("replyToken", "")
            asyncio.create_task(_handle_line_event(text, reply_token, uid))
    return {"ok": True}


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0" if CLOUD_MODE else "127.0.0.1")
    port = int(os.environ.get("PORT", 8765))
    uvicorn.run(app, host=host, port=port)
