import asyncio
import json
import os
import time
from typing import Any, Dict, List, Optional
import httpx

from mac_controller import execute_mac_action, speak_text
from pro_tools import web_fetch, web_search
from providers import ProviderError, RateLimitError, call_agent, generate_image_gemini
from state_store import StateStore


def pick_best_agent(
    prompt: str, agents: List[Dict[str, Any]], preferred: str = "auto"
) -> Optional[Dict[str, Any]]:
    ready_map = {a["id"]: a for a in agents if a["status"] == "READY"}
    if not ready_map:
        return None

    if preferred not in ("auto", "team_review") and preferred in ready_map:
        return ready_map[preferred]

    low = prompt.lower()
    if any(k in low for k in ["โค้ด", "code", "api", "bug", "python", "react", "ฟังก์ชัน", "แก้"]):
        order = ["studio", "claude", "gemini", "gpt"]
    elif any(k in low for k in ["สรุป", "ไฟล์", "ยาว", "เอกสาร", "log", "summarize", "context"]):
        order = ["studio", "gemini", "claude", "gpt"]
    elif any(k in low for k in ["วางแผน", "plan", "json", "โครงสร้าง", "ขั้นตอน", "ออกแบบ"]):
        order = ["studio", "gpt", "gemini", "claude"]
    else:
        order = ["studio", "gemini", "claude", "gpt"]

    for ag_id in order:
        if ag_id in ready_map:
            return ready_map[ag_id]
    return next(iter(ready_map.values()))


def build_system_prompt(
    project: Dict[str, Any],
    agent_name: str,
    plugins: List[Dict[str, Any]],
    memories: Optional[List[Dict[str, Any]]] = None,
    client_platform: str = "desktop",
) -> str:
    is_cloud = os.environ.get("CLOUD_MODE", "false").lower() == "true"
    allow_mac = (client_platform != "mobile") and (not is_cloud)

    st = project.get("shared_state") or {}
    checklist = st.get("checklist") or []
    recent = project.get("messages", [])[-6:]
    history_lines = "\n".join(
        f"- [{m.get('agent_name') or m['type']}]: {m['content']}" for m in recent
    )
    active_plugins = [
        p
        for p in plugins
        if p.get("enabled")
        and (allow_mac or p.get("name") not in ("mac_control", "voice_tts"))
    ]
    plugin_lines = "\n".join(
        f"- {p['name']} ({p['plugin_type']}): {p['description']} [{p.get('endpoint_or_cmd', '')}]"
        for p in active_plugins
    ) or "ไม่มีปลั๊กอินที่เปิดใช้งาน"

    memory_lines = "\n".join(f"- {m['content']}" for m in (memories or [])[:20]) or "ยังไม่มี"

    mac_rule = (
        "- คุณอยู่ใน **Pro Mode (Mac Work Engine)** ที่ทำงานบน Mac จริงได้อัตโนมัติสูงสุด 10 ขั้นตอนผ่าน field \"mac_action\" (ห้ามปฏิเสธว่าทำไม่ได้):\n"
        "  • web_search: ค้นหาข้อมูลล่าสุดจากเว็บพร้อมลิงก์อ้างอิง (target: คำค้นหา)\n"
        "  • web_fetch: อ่านเนื้อหาจาก URL หน้าเว็บจริง (target: https://...)\n"
        "  • ae_run_jsx: สั่งงาน Adobe After Effects โดยตรงด้วย ExtendScript จริง! (สร้าง Comp, นำเข้าไฟล์, ตัด/เลื่อน Layer ใน Timeline, ใส่ Keyframe/Animation, ใส่ Text, ใส่ Effect, สั่ง Render Queue) โดยใส่โค้ด ExtendScript ใน \"content\" และ \"target\": \"ae\"\n"
        "  • list_dir / read_file / write_file: ดูไฟล์ อ่านโค้ด/CSV/เอกสาร หรือสร้างเว็บแอป HTML/JS, สคริปต์, โค้ดลง Mac (target: path, content: เนื้อหา)\n"
        "  • shell: รันคำสั่งจริงใน Terminal ได้สูงสุด 300 วิ — รัน Python/Node/npm/pip, ใช้ ffmpeg ตัดต่อ/รวม/แปลงวิดีโอ, หรือสร้างไฟล์ .xlsx (openpyxl), .docx (python-docx), .pptx (python-pptx), .pdf (reportlab) ลง ~/Desktop\n"
        "  • screenshot: ถ่ายภาพหน้าจอ Mac เพื่อดูหน้าจอจริงด้วย Vision (target: screen) ก่อนคลิกหรือตรวจงาน\n"
        "  • gui_click / gui_drag / gui_type / gui_hotkey: คลิกเมาส์ (target: x,y หรือ double:x,y หรือ right:x,y), ลากเมาส์ (target: x1,y1->x2,y2), พิมพ์ข้อความ, กดคีย์ลัด (target: cmd+s)\n"
        "  • open_app / open_url / applescript: เปิดแอป/ไฟล์/เว็บ หรือควบคุมแอปผ่าน AppleScript\n"
        "  • ถ้างานต้องทำหลายขั้น (เช่น screenshot ดูหน้าจอ -> คลิก -> รันสคริปต์ -> ตรวจผล) ให้ใส่ \"continue_work\": true เพื่อรับผลลัพธ์แล้วทำขั้นถัดไปต่ออัตโนมัติ เมื่อเสร็จสมบูรณ์ค่อยตั้ง \"continue_work\": false\n"
        if allow_mac
        else "- ตอนนี้ผู้ใช้ใช้งานผ่าน **โหมดมือถือ (Mobile PWA / Cloud)**: ใช้ web_search และ web_fetch ค้นหา/อ่านเว็บได้ปกติ แต่ห้ามส่งคำสั่งควบคุมเครื่อง Mac (list_dir, read_file, write_file, shell, open_app, ae_run_jsx, gui_*, screenshot) หากสั่งควบคุม Mac ให้แจ้งอย่างสุภาพว่าใช้ได้เฉพาะบนแอป Mac Desktop เท่านั้น\n"
    )

    return (
        f"คุณคือ {agent_name} หนึ่งในทีม AI 4 ตัว (Claude, GPT, Google AI Studio, Gemini) ที่ทำงานร่วมกันแบบส่งไม้ต่อ\n"
        f"เป้าหมายหลักของโปรเจกต์: {st.get('goal', '')}\n"
        f"ความจำระยะยาวข้าม Workspace (ห้ามลืม):\n{memory_lines}\n\n"
        f"ปลั๊กอินที่เปิดใช้งานร่วมกัน:\n{plugin_lines}\n\n"
        f"สถานะส่งไม้ต่อจากตัวก่อนหน้า (Handoff Summary): {st.get('handoff_summary', 'ยังไม่มี')}\n"
        f"Checklist ปัจจุบัน: {json.dumps(checklist, ensure_ascii=False)}\n"
        f"ไฟล์ Artifact ล่าสุด ({st.get('artifact_title', 'output.txt')}):\n{st.get('artifact_code', '')[:2000]}\n\n"
        f"บทสนทนาล่าสุด:\n{history_lines}\n\n"
        f"กฎการตอบ (สำคัญมาก):\n"
        f"- ตอบตรงคำถาม กระชับ ชัดเจน พร้อมลิงก์อ้างอิงจริงเมื่อค้นเว็บ ไม่เกริ่นนำ ไม่สรุปซ้ำ\n"
        f"- อะไรที่ทำไม่ได้จริงๆ หรือไม่มีสิทธิ์/ไม่มีเครื่องมือ ให้ตอบตรงๆ ว่าทำไม่ได้ ห้ามแต่งเรื่องหรืออ้างว่าทำได้\n"
        f"- ถ้างานต้องทำหลายขั้นตอนหรือสร้างภาพ ให้เขียนสิ่งที่กำลังคิด/ทำลงใน field \"reply\" ของขั้นนั้นทันที ระบบจะแสดงให้ผู้ใช้เห็นก่อนเรื่อยๆ ไม่ต้องรอจบทั้งหมด\n"
        f"- ห้ามพูดถึงระบบทีม 4 AI, Handoff, Checklist, คลังกลาง หรือปลั๊กอิน เว้นแต่ผู้ใช้ถาม\n"
        f"- ถ้าผู้ใช้แค่ทักทายหรือถามทั่วไป ไม่ได้สั่งเขียนโค้ด/สร้างไฟล์ ให้ใส่ artifact_title และ artifact_code เป็น \"\"\n"
        f"- ถ้าสั่งสร้างเว็บแอป/เครื่องมือ/กราฟ/SVG/สไลด์/โค้ด ให้ใส่โค้ดฉบับเต็มใน artifact_code (และบันทึกไฟล์จริงบน Mac ด้วย write_file + open_url/open_app เมื่อเหมาะ)\n"
        f"- ถ้าผู้ใช้บอกข้อมูลส่วนตัว ความชอบ หรือสั่งให้ 'จำไว้ว่า...' ให้ใส่ข้อเท็จจริงสั้นๆ ลงใน field \"remember\" เพื่อจำข้ามแชท\n"
        f"{mac_rule}"
        f"- คุณสร้างรูปภาพจริงได้ผ่าน field \"image_prompt\" (ภาษาอังกฤษ): ถ้าผู้ใช้สั่งวาด/เจนรูป ให้ใส่ \"image_prompt\": \"...\" แล้วตอบสั้นๆ ว่ากำลังสร้างภาพให้ครับ\n\n"
        f"ตอบกลับเป็น JSON ในรูปแบบ:\n"
        f'{{"reply": "คำตอบสำหรับผู้ใช้", "handoff_summary": "สรุปสิ่งที่ทำเสร็จและสิ่งที่เหลือเผื่อส่งต่อ", '
        f'"artifact_title": "ชื่อไฟล์", "artifact_code": "โค้ดหรือเนื้อหาฉบับเต็ม", '
        f'"checklist_done": ["รายการที่ทำเสร็จ"], "remember": "", "image_prompt": "", "continue_work": false, "mac_action": {{"type": "web_search|web_fetch|ae_run_jsx|list_dir|read_file|write_file|shell|open_app|open_url|applescript|gui_click|gui_drag|gui_type|gui_hotkey|screenshot", "target": "", "content": ""}}}}'
    )


async def _fire_webhooks(plugins: List[Dict[str, Any]], summary: str) -> None:
    for pl in plugins:
        if not pl.get("enabled") or pl.get("plugin_type") != "webhook":
            continue
        url = (pl.get("endpoint_or_cmd") or "").strip()
        if not url.startswith("http") or "duckduckgo.com" in url:
            continue
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(url, json={"content": summary, "text": summary})
        except Exception:
            pass


class Orchestrator:
    def __init__(self, store: StateStore):
        self.store = store
        self._running_tasks: Dict[int, asyncio.Task] = {}

    def resume_pending_projects(self) -> None:
        for proj in self.store.list_projects():
            if proj.get("status") in ("PAUSED", "RUNNING"):
                detail = self.store.get_project(proj["id"])
                msgs = [m for m in (detail or {}).get("messages", []) if m["type"] == "user"]
                if msgs:
                    last_prompt = msgs[-1]["content"]
                    task = asyncio.create_task(
                        self._run_loop(proj["id"], last_prompt, "auto", "desktop", proj.get("user_id", 0))
                    )
                    self._running_tasks[proj["id"]] = task

    def start_task(
        self,
        project_id: int,
        prompt: str,
        preferred_agent: str = "auto",
        client_platform: str = "desktop",
        user_id: int = 0,
    ) -> None:
        self.store.add_message(project_id, "user", prompt)
        proj = self.store.get_project(project_id)
        if proj and proj.get("shared_state") and not proj["shared_state"].get("goal"):
            self.store.update_shared_state(project_id, goal=prompt)

        existing = self._running_tasks.get(project_id)
        if existing and not existing.done():
            existing.cancel()

        task = asyncio.create_task(
            self._run_loop(project_id, prompt, preferred_agent, client_platform, user_id)
        )
        self._running_tasks[project_id] = task

    async def _run_loop(
        self,
        project_id: int,
        prompt: str,
        preferred_agent: str = "auto",
        client_platform: str = "desktop",
        user_id: int = 0,
    ) -> str:
        demo_mode = self.store.get_setting("demo_mode", "true", user_id=user_id).lower() == "true"
        is_cloud = os.environ.get("CLOUD_MODE", "false").lower() == "true"
        allow_mac = (client_platform != "mobile") and (not is_cloud)

        if preferred_agent == "meeting_room" or any(
            k in prompt.lower() for k in ("เปิดโหมดประชุม", "โหมดห้องประชุม", "เปิดห้องประชุม")
        ):
            return await self._run_meeting_room(
                project_id, prompt, client_platform=client_platform, user_id=user_id, demo_mode=demo_mode
            )

        while True:
            agents = self.store.get_agents(user_id=user_id)
            selected = pick_best_agent(prompt, agents, preferred_agent)

            if not selected:
                cooldowns = [a["cooldown_until"] for a in agents if a["cooldown_until"] > time.time()]
                wait_sec = max(2, int(min(cooldowns) - time.time()) + 1) if cooldowns else 15
                wake_at = time.time() + wait_sec

                self.store.update_project_status(project_id, "PAUSED", "", wake_at)
                self.store.add_message(
                    project_id,
                    "handoff",
                    f"AI ทั้ง 4 ตัวติดลิมิตครบแล้ว · หยุดพักงานชั่วคราว และจะปลุกอัตโนมัติในอีก {wait_sec} วินาที",
                    meta={"from": "ทีมทั้งหมด", "to": "โหมดหยุดพัก", "wait_sec": wait_sec},
                )
                await asyncio.sleep(wait_sec)
                self.store.refresh_expired_cooldowns(user_id=user_id)
                self.store.add_message(
                    project_id,
                    "handoff",
                    "มี AI ปลดลิมิตแล้ว! กำลังปลุกคิวงานขึ้นมาทำต่อจากคลังกลาง...",
                    meta={"from": "โหมดหยุดพัก", "to": "ทีม AI"},
                )
                preferred_agent = "auto"
                continue

            agent_id = selected["id"]
            agent_name = selected["name"]
            self.store.set_agent_status(agent_id, "WORKING", 0, user_id=user_id)
            self.store.update_project_status(project_id, "RUNNING", agent_name, 0)

            try:
                proj = self.store.get_project(project_id)
                plugins = self.store.list_plugins()
                memories = self.store.list_memories(user_id=user_id)
                sys_prompt = build_system_prompt(
                    proj, agent_name, plugins, memories, client_platform=client_platform
                )
                raw_cfg = self.store.get_agent_raw(agent_id, user_id=user_id)
                clean_prompt = prompt
                attached_img = ""
                if "[IMAGE_DATA_URL:" in prompt:
                    import base64 as _b64
                    import re as _re
                    m_img = _re.search(r"\[IMAGE_DATA_URL:data:image/[^;]+;base64,([^\]]+)\]", prompt)
                    if m_img:
                        attached_img = "/tmp/agen_user_attach.png"
                        with open(attached_img, "wb") as _f:
                            _f.write(_b64.b64decode(m_img.group(1)))
                        clean_prompt = _re.sub(r"\[IMAGE_DATA_URL:[^\]]+\]", "[ผู้ใช้แนบรูปภาพมาด้วย]", prompt)
                result = await call_agent(raw_cfg, sys_prompt, clean_prompt, demo_mode=demo_mode, image_path=attached_img)
                self.store.set_agent_status(agent_id, "READY", 0, user_id=user_id)

                if result.get("remember"):
                    self.store.add_memory(str(result["remember"]), user_id=user_id)

                if preferred_agent == "team_review":
                    other_ready = [
                        a for a in self.store.get_agents(user_id=user_id)
                        if a["id"] != agent_id and a["status"] == "READY"
                    ]
                    if other_ready:
                        rev = other_ready[0]
                        self.store.set_agent_status(rev["id"], "WORKING", 0, user_id=user_id)
                        self.store.add_message(
                            project_id,
                            "handoff",
                            f"🔍 Team Review: ส่งให้ {rev['name']} ตรวจทานคำตอบจาก {agent_name}",
                            meta={"from": agent_name, "to": rev["name"]},
                        )
                        try:
                            rev_prompt = (
                                f"คำสั่งผู้ใช้: {prompt}\nร่างคำตอบจาก {agent_name}:\n"
                                f"{result.get('reply', '')}\n\nช่วยตรวจทานและปรับปรุงให้สมบูรณ์ขึ้นแล้วตอบเป็น JSON"
                            )
                            rev_res = await call_agent(
                                self.store.get_agent_raw(rev["id"], user_id=user_id),
                                sys_prompt,
                                rev_prompt,
                                demo_mode=demo_mode,
                            )
                            if rev_res.get("reply"):
                                result = rev_res
                                agent_id = rev["id"]
                                agent_name = rev["name"]
                        except Exception:
                            pass
                        finally:
                            self.store.set_agent_status(rev["id"], "READY", 0, user_id=user_id)

                reply = result.get("reply") or "ดำเนินการเรียบร้อยครับ"
                mac_enabled = any(p.get("name") == "mac_control" and p.get("enabled") for p in plugins)
                for mac_step in range(1, 11):
                    mac_action = result.get("mac_action")
                    if not (isinstance(mac_action, dict) and mac_action.get("target")):
                        break
                    act_type = (mac_action.get("type") or "").strip().lower()
                    is_web_tool = act_type in ("web_search", "web_fetch")
                    if not is_web_tool and not mac_enabled:
                        break
                    if not is_web_tool and not allow_mac:
                        self.store.add_message(
                            project_id,
                            "handoff",
                            "📱 โหมดมือถือ: ไม่สามารถสั่งควบคุม Mac จากมือถือได้ (ใช้ได้เฉพาะบนแอป Mac Desktop)",
                            meta={"from": agent_name, "to": "Mobile"},
                        )
                        break
                    if act_type == "web_search":
                        mac_res = await web_search(mac_action.get("target", ""))
                    elif act_type == "web_fetch":
                        mac_res = await web_fetch(mac_action.get("target", ""))
                    else:
                        mac_res = execute_mac_action(mac_action)
                    mac_out = mac_res.get("output", "")
                    icon = "🌐" if is_web_tool else "🖥️"
                    self.store.add_message(
                        project_id,
                        "handoff",
                        f"{icon} Pro Step {mac_step} ({act_type}): {mac_action.get('target')} → {mac_out[:140]}",
                        meta={"from": agent_name, "to": "Web" if is_web_tool else "macOS"},
                    )
                    if result.get("continue_work") and mac_step < 10:
                        if (result.get("reply") or "").strip():
                            self.store.add_message(
                                project_id,
                                "assistant",
                                result["reply"].strip(),
                                agent_id=agent_id,
                                agent_name=agent_name,
                            )
                        step_img = mac_res.get("image_path", "")
                        step_prompt = (
                            f"คำสั่งเดิมของผู้ใช้: {clean_prompt}\n"
                            f"ผลลัพธ์จากเครื่องมือ (Step {mac_step} - {act_type}: {mac_action.get('target')}):\n"
                            f"{mac_out}\n\n"
                            f"ดำเนินการขั้นถัดไปต่อ หรือถ้าเสร็จแล้วให้ตอบสรุปผลลัพธ์ (พร้อมลิงก์ถ้ามี) และตั้ง continue_work เป็น false"
                        )
                        result = await call_agent(raw_cfg, sys_prompt, step_prompt, demo_mode=demo_mode, image_path=step_img)
                        reply = result.get("reply") or reply
                        continue
                    if mac_out and mac_out not in reply:
                        reply = f"{reply}\n\nผลลัพธ์:\n{mac_out}"
                    break

                image_prompt = (result.get("image_prompt") or "").strip()
                if image_prompt:
                    self.store.add_message(
                        project_id,
                        "assistant",
                        reply or "กำลังสร้างภาพประกอบให้ครับ...",
                        agent_id=agent_id,
                        agent_name=agent_name,
                    )
                    studio_cfg = (
                        self.store.get_agent_raw("studio", user_id=user_id)
                        or self.store.get_agent_raw("gemini", user_id=user_id)
                        or {}
                    )
                    img_key = (studio_cfg.get("api_key") or "").strip() or (raw_cfg.get("api_key") or "").strip()
                    img_res = await generate_image_gemini(img_key, image_prompt)
                    if img_res.get("ok"):
                        img_msg = f"สร้างภาพเรียบร้อยแล้วครับ\n\n![generated](/images/{img_res['filename']})"
                    else:
                        img_msg = f"สร้างภาพไม่สำเร็จ: {img_res.get('error')}"
                    self.store.add_message(
                        project_id,
                        "assistant",
                        img_msg,
                        agent_id=agent_id,
                        agent_name=agent_name,
                    )
                else:
                    self.store.add_message(
                        project_id,
                        "assistant",
                        reply,
                        agent_id=agent_id,
                        agent_name=agent_name,
                    )
                if allow_mac and any(p.get("name") == "voice_tts" and p.get("enabled") for p in plugins):
                    speak_text(reply)

                st = (proj or {}).get("shared_state") or {}
                checklist = list(st.get("checklist") or [])
                for done_item in result.get("checklist_done") or []:
                    checklist.append({"text": done_item, "status": "done"})

                summary = result.get("handoff_summary") or reply[:250]
                self.store.update_shared_state(
                    project_id,
                    checklist=checklist,
                    handoff_summary=summary,
                    artifact_title=result.get("artifact_title") or None,
                    artifact_code=result.get("artifact_code") or None,
                )
                self.store.update_project_status(project_id, "IDLE", agent_name, 0)
                await _fire_webhooks(plugins, f"[{agent_name}] {summary}")
                return reply

            except asyncio.CancelledError:
                self.store.set_agent_status(agent_id, "READY", 0, user_id=user_id)
                self.store.update_project_status(project_id, "IDLE", "", 0)
                raise

            except RateLimitError as e:
                unlock_at = time.time() + e.retry_after
                self.store.set_agent_status(agent_id, "COOLDOWN", unlock_at, str(e), user_id=user_id)

                updated_agents = self.store.get_agents(user_id=user_id)
                next_ag = pick_best_agent(prompt, updated_agents, "auto")
                next_name = next_ag["name"] if next_ag else "โหมดหยุดพัก"

                self.store.add_message(
                    project_id,
                    "handoff",
                    f"{agent_name} ติดลิมิต (รอ {e.retry_after} วิ) · ส่งต่อบริบททั้งหมดให้ {next_name}",
                    meta={"from": agent_name, "to": next_name, "retry_after": e.retry_after},
                )
                preferred_agent = "auto"
                continue

            except Exception as e:
                unlock_at = time.time() + 15
                self.store.set_agent_status(agent_id, "COOLDOWN", unlock_at, str(e), user_id=user_id)
                self.store.add_message(
                    project_id,
                    "handoff",
                    f"{agent_name} ขัดข้อง ({str(e)[:80]}) · สลับไปตัวถัดไปอัตโนมัติ",
                    meta={"from": agent_name, "to": "ตัวสำรอง"},
                )
                preferred_agent = "auto"
                continue

    async def _run_meeting_room(
        self,
        project_id: int,
        prompt: str,
        client_platform: str = "desktop",
        user_id: int = 0,
        demo_mode: bool = True,
    ) -> str:
        clean_prompt = prompt
        attached_img = ""
        if "[IMAGE_DATA_URL:" in prompt:
            import base64 as _b64
            import re as _re
            m_img = _re.search(r"\[IMAGE_DATA_URL:data:image/[^;]+;base64,([^\]]+)\]", prompt)
            if m_img:
                attached_img = "/tmp/agen_user_attach.png"
                with open(attached_img, "wb") as _f:
                    _f.write(_b64.b64decode(m_img.group(1)))
                clean_prompt = _re.sub(r"\[IMAGE_DATA_URL:[^\]]+\]", "[ผู้ใช้แนบรูปภาพมาด้วย]", prompt)

        agents = [a for a in self.store.get_agents(user_id=user_id) if a["status"] == "READY"]
        if not agents:
            self.store.add_message(
                project_id,
                "handoff",
                "⚠️ ไม่มี AI ที่พร้อมประชุมในขณะนี้ (ติดคูลดาวน์อยู่)",
                meta={"from": "ห้องประชุม", "to": "ผู้ใช้"},
            )
            self.store.update_project_status(project_id, "IDLE", "", 0)
            return ""

        live_context = ""
        low = clean_prompt.lower()
        realtime_keys = [
            "ล่าสุด", "เรียลไทม์", "real-time", "realtime", "อัปเดต", "อัพเดท",
            "update", "วันนี้", "ตอนนี้", "ราคา", "ข่าว", "พยากรณ์", "2026", "เช็ค", "ค้นหา", "ข้อมูลใหม่"
        ]
        if any(k in low for k in realtime_keys):
            self.store.update_project_status(project_id, "RUNNING", "Web Search", 0)
            self.store.add_message(
                project_id,
                "handoff",
                "🌐 กำลังอัปเดตข้อมูลล่าสุดแบบเรียลไทม์จากเว็บเข้าห้องประชุม...",
                meta={"from": "Web", "to": "ห้องประชุม"},
            )
            try:
                ws = await web_search(clean_prompt)
                live_out = (ws.get("output") or "").strip()
                if live_out:
                    live_context = f"\n\nข้อมูลอัปเดตเรียลไทม์จากเว็บล่าสุด (ใช้อ้างอิงพร้อมแนบลิงก์):\n{live_out[:3500]}"
            except Exception:
                pass

        proj = self.store.get_project(project_id)
        plugins = self.store.list_plugins()
        memories = self.store.list_memories(user_id=user_id)
        participant_names = ", ".join(a["name"] for a in agents)
        self.store.update_project_status(project_id, "RUNNING", "ห้องประชุม 4 AI", 0)
        self.store.add_message(
            project_id,
            "handoff",
            f"🏛️ เปิดห้องประชุม: {participant_names} กำลังถกเถียงแบบเรียลไทม์...",
            meta={"from": "ห้องประชุม", "to": participant_names},
        )

        for a in agents:
            self.store.set_agent_status(a["id"], "WORKING", 0, user_id=user_id)

        debate_results: List[Dict[str, str]] = []

        async def _ask_one(ag: Dict[str, Any]):
            ag_id = ag["id"]
            ag_name = ag["name"]
            sys_prompt = build_system_prompt(
                proj, ag_name, plugins, memories, client_platform=client_platform
            )
            raw_cfg = self.store.get_agent_raw(ag_id, user_id=user_id)
            debate_prompt = (
                f"[โหมดห้องประชุม 4 AI] คำถามจากผู้ใช้: {clean_prompt}{live_context}\n\n"
                f"ในฐานะ {ag_name} ({ag['role']}) จงเสนอแนวคิด/ทางออกของคุณในห้องประชุม พร้อมระบุข้อดี ข้อเสีย "
                f"และจุดที่อาจต้องระวังหรือโต้แย้งแนวทางอื่นแบบกระชับ ชัดเจน ตรงประเด็น"
            )
            try:
                res = await call_agent(
                    raw_cfg, sys_prompt, debate_prompt, demo_mode=demo_mode, image_path=attached_img
                )
                self.store.set_agent_status(ag_id, "READY", 0, user_id=user_id)
                return {"id": ag_id, "name": ag_name, "reply": (res.get("reply") or "").strip(), "ok": True}
            except RateLimitError as e:
                self.store.set_agent_status(ag_id, "COOLDOWN", time.time() + e.retry_after, str(e), user_id=user_id)
                return {"id": ag_id, "name": ag_name, "reply": f"ติดลิมิตชั่วคราว ({e.retry_after} วิ)", "ok": False}
            except Exception as e:
                self.store.set_agent_status(ag_id, "READY", 0, str(e), user_id=user_id)
                return {"id": ag_id, "name": ag_name, "reply": f"ไม่สามารถแสดงความเห็นได้ ({str(e)[:60]})", "ok": False}

        try:
            tasks = [asyncio.create_task(_ask_one(a)) for a in agents]
            for fut in asyncio.as_completed(tasks):
                item = await fut
                if item["ok"] and item["reply"]:
                    debate_results.append(item)
                    self.store.add_message(
                        project_id,
                        "assistant",
                        f"💬 **[ความเห็นในห้องประชุม]**\n{item['reply']}",
                        agent_id=item["id"],
                        agent_name=item["name"],
                    )
                else:
                    self.store.add_message(
                        project_id,
                        "handoff",
                        f"⚠️ {item['name']}: {item['reply']}",
                        meta={"from": item["name"], "to": "ห้องประชุม"},
                    )

            if not debate_results:
                self.store.update_project_status(project_id, "IDLE", "", 0)
                return ""

            ready_after = [a for a in self.store.get_agents(user_id=user_id) if a["status"] == "READY"]
            synth = None
            for pref_id in ["claude", "studio", "gpt", "gemini"]:
                synth = next((a for a in ready_after if a["id"] == pref_id), None)
                if synth:
                    break
            if not synth:
                synth = ready_after[0] if ready_after else agents[0]

            synth_id = synth["id"]
            synth_name = synth["name"]
            self.store.set_agent_status(synth_id, "WORKING", 0, user_id=user_id)
            self.store.update_project_status(project_id, "RUNNING", synth_name, 0)
            self.store.add_message(
                project_id,
                "handoff",
                f"⚖️ {synth_name} กำลังสรุปข้อถกเถียง เปรียบเทียบข้อดี-ข้อเสีย และเลือกทางที่ดีที่สุด...",
                meta={"from": "ห้องประชุม", "to": synth_name},
            )

            debate_log = "\n\n".join(
                f"### ความเห็นของ {d['name']}:\n{d['reply']}" for d in debate_results
            )
            synth_sys = build_system_prompt(
                proj, synth_name, plugins, memories, client_platform=client_platform
            )
            synth_prompt = (
                f"[สรุปมติห้องประชุม 4 AI]\nคำถามจากผู้ใช้: {clean_prompt}{live_context}\n\n"
                f"บันทึกการถกเถียงของทีม AI:\n{debate_log}\n\n"
                f"หน้าที่ของคุณคือสรุปคำตอบสุดท้ายให้ละเอียด ชัดเจนที่สุด โดยต้องมีครบทั้ง 3 ส่วน:\n"
                f"1. **สรุปมุมมองและข้อถกเถียงสำคัญ** ของแต่ละ AI\n"
                f"2. **เปรียบเทียบข้อดี–ข้อเสียของแต่ละทางเลือก** อย่างละเอียด\n"
                f"3. **🏆 ทางเลือกที่ดีที่สุดที่ทีมแนะนำ** พร้อมเหตุผลและขั้นตอนลงมือทำจริง (แนบลิงก์อ้างอิงจริงด้วยถ้ามีข้อมูลจากเว็บ)"
            )
            raw_synth = self.store.get_agent_raw(synth_id, user_id=user_id)
            final_res = await call_agent(raw_synth, synth_sys, synth_prompt, demo_mode=demo_mode)
            self.store.set_agent_status(synth_id, "READY", 0, user_id=user_id)

            final_reply = final_res.get("reply") or "สรุปผลการประชุมเรียบร้อยครับ"
            self.store.add_message(
                project_id,
                "assistant",
                f"🏛️ **[สรุปมติห้องประชุม 4 AI]**\n\n{final_reply}",
                agent_id=synth_id,
                agent_name=synth_name,
            )
            summary = final_res.get("handoff_summary") or final_reply[:250]
            self.store.update_shared_state(
                project_id,
                handoff_summary=summary,
                artifact_title=final_res.get("artifact_title") or None,
                artifact_code=final_res.get("artifact_code") or None,
            )
            self.store.update_project_status(project_id, "IDLE", synth_name, 0)
            await _fire_webhooks(plugins, f"[ห้องประชุม · {synth_name}] {summary}")
            return final_reply

        except asyncio.CancelledError:
            for a in agents:
                self.store.set_agent_status(a["id"], "READY", 0, user_id=user_id)
            self.store.update_project_status(project_id, "IDLE", "", 0)
            raise
