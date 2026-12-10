import ctypes
import ctypes.util
import glob
import os
import subprocess
from typing import Any, Dict

BLOCKED_PATTERNS = [
    "rm -rf /",
    "rm -rf /*",
    "mkfs",
    "dd if=",
    ":(){ :|:& };:",
    "shutdown",
    "reboot",
]


class _CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def _cg():
    cg_path = ctypes.util.find_library("CoreGraphics")
    cg = ctypes.CDLL(cg_path)
    cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    cg.CGEventCreateMouseEvent.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        _CGPoint,
        ctypes.c_uint32,
    ]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    cg.CGEventSetIntegerValueField.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_int64,
    ]
    cg.CFRelease.argtypes = [ctypes.c_void_p]
    return cg


def _mouse_event(cg, ev_type: int, x: float, y: float, button: int = 0, click_count: int = 1):
    ev = cg.CGEventCreateMouseEvent(None, ev_type, _CGPoint(x, y), button)
    if click_count > 1:
        cg.CGEventSetIntegerValueField(ev, 1, click_count)  # kCGMouseEventClickState
    cg.CGEventPost(0, ev)  # kCGHIDEventTap
    cg.CFRelease(ev)


def _find_after_effects_app() -> str:
    try:
        res = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of every application process whose name contains "After Effects"'],
            capture_output=True,
            text=True,
            timeout=5,
        )
        running = (res.stdout or "").strip()
        if running:
            return running.split(",")[0].strip()
    except Exception:
        pass
    matches = sorted(glob.glob("/Applications/Adobe After Effects*/Adobe After Effects*.app"), reverse=True)
    if matches:
        return os.path.basename(matches[0]).replace(".app", "")
    return ""


def execute_mac_action(action: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(action, dict):
        return {"ok": False, "output": "รูปแบบคำสั่ง Mac ไม่ถูกต้อง"}

    act_type = (action.get("type") or "").strip().lower()
    target = (action.get("target") or "").strip()
    if not act_type or not target:
        return {"ok": False, "output": "ไม่ได้ระบุประเภทหรือคำสั่ง"}

    low = target.lower()
    if any(b in low for b in BLOCKED_PATTERNS):
        return {"ok": False, "output": f"บล็อกคำสั่งอันตราย: {target}"}

    try:
        if act_type == "open_app":
            res = subprocess.run(["open", "-a", target], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return {"ok": True, "output": f"เปิดแอป {target} เรียบร้อย"}

            tokens = [t for t in target.lower().replace(".app", "").split() if t]
            search_dirs = [
                "/Applications/*.app",
                "/Applications/*/*.app",
                "/System/Applications/*.app",
                "/System/Applications/Utilities/*.app",
                os.path.expanduser("~/Applications/*.app"),
            ]
            best_match = None
            for pattern in search_dirs:
                for app_path in glob.glob(pattern):
                    app_name = os.path.basename(app_path).lower()
                    if all(tok in app_name for tok in tokens):
                        best_match = app_path
                        break
                if best_match:
                    break

            if best_match:
                res2 = subprocess.run(["open", best_match], capture_output=True, text=True, timeout=10)
                if res2.returncode == 0:
                    return {"ok": True, "output": f"เปิดแอป {os.path.basename(best_match)} เรียบร้อย"}

            return {"ok": False, "output": (res.stderr or res.stdout or "ไม่พบแอปนี้ในเครื่อง").strip()}

        if act_type == "open_url":
            if not (target.startswith("http://") or target.startswith("https://") or target.startswith("x-apple.systempreferences:") or target.startswith("file://")):
                return {"ok": False, "output": "URL ต้องขึ้นต้นด้วย http://, https:// หรือ file://"}
            res = subprocess.run(["open", target], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return {"ok": True, "output": f"เปิด {target} เรียบร้อย"}
            return {"ok": False, "output": (res.stderr or "เปิดลิงก์ไม่สำเร็จ").strip()}

        if act_type == "applescript":
            res = subprocess.run(["osascript", "-e", target], capture_output=True, text=True, timeout=20)
            out = (res.stdout or res.stderr or "").strip()
            return {
                "ok": res.returncode == 0,
                "output": out or ("รัน AppleScript สำเร็จ" if res.returncode == 0 else "AppleScript error"),
            }

        if act_type == "ae_run_jsx":
            ae_name = _find_after_effects_app()
            if not ae_name:
                return {"ok": False, "output": "ไม่พบโปรแกรม Adobe After Effects ในเครื่อง (/Applications)"}
            jsx_code = action.get("content") or target
            jsx_path = "/tmp/agen_ae_script.jsx"
            with open(jsx_path, "w", encoding="utf-8") as f:
                f.write(str(jsx_code))
            apple = f'tell application "{ae_name}"\nactivate\nDoScriptFile POSIX file "{jsx_path}"\nend tell'
            res = subprocess.run(["osascript", "-e", apple], capture_output=True, text=True, timeout=30)
            out = (res.stdout or res.stderr or "").strip()
            return {
                "ok": res.returncode == 0,
                "output": out or f"รัน ExtendScript ใน {ae_name} สำเร็จ",
            }

        if act_type == "shell":
            res = subprocess.run(
                ["bash", "-lc", target],
                capture_output=True,
                text=True,
                timeout=300,
                cwd=os.path.expanduser("~"),
            )
            out = ((res.stdout or "") + ("\n" + res.stderr if res.stderr else "")).strip()
            return {
                "ok": res.returncode == 0,
                "output": out[:4000] if out else ("รันคำสั่งสำเร็จ" if res.returncode == 0 else f"Exit {res.returncode}"),
            }

        if act_type == "list_dir":
            dir_path = os.path.expanduser(target)
            if not os.path.isdir(dir_path):
                return {"ok": False, "output": f"ไม่พบโฟลเดอร์: {dir_path}"}
            items = sorted(os.listdir(dir_path))[:100]
            lines = []
            for name in items:
                full = os.path.join(dir_path, name)
                tag = "[DIR]" if os.path.isdir(full) else f"[{os.path.getsize(full)} B]"
                lines.append(f"{name} {tag}")
            return {"ok": True, "output": "\n".join(lines) or "(โฟลเดอร์ว่าง)"}

        if act_type == "read_file":
            file_path = os.path.expanduser(target)
            if not os.path.isfile(file_path):
                return {"ok": False, "output": f"ไม่พบไฟล์: {file_path}"}
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                data = f.read(8000)
            return {"ok": True, "output": data or "(ไฟล์ว่าง)"}

        if act_type == "write_file":
            file_path = os.path.expanduser(target)
            content = action.get("content")
            if content is None:
                return {"ok": False, "output": "ต้องระบุ field 'content' สำหรับ write_file"}
            parent = os.path.dirname(file_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(str(content))
            return {"ok": True, "output": f"เขียนไฟล์ {file_path} เรียบร้อย ({len(str(content))} ตัวอักษร)"}

        if act_type == "gui_click":
            import time as _time
            raw = target.lower()
            mode = "left"
            if ":" in raw:
                mode, raw = raw.split(":", 1)
            x_s, y_s = [p.strip() for p in raw.split(",", 1)]
            x, y = float(x_s), float(y_s)
            cg = _cg()
            _mouse_event(cg, 5, x, y)  # mouseMoved
            _time.sleep(0.05)
            if mode == "right":
                _mouse_event(cg, 3, x, y, 1)  # rightMouseDown
                _time.sleep(0.05)
                _mouse_event(cg, 4, x, y, 1)  # rightMouseUp
            elif mode == "double":
                _mouse_event(cg, 1, x, y, 0, 1)
                _mouse_event(cg, 2, x, y, 0, 1)
                _time.sleep(0.05)
                _mouse_event(cg, 1, x, y, 0, 2)
                _mouse_event(cg, 2, x, y, 0, 2)
            else:
                _mouse_event(cg, 1, x, y, 0)  # leftMouseDown
                _time.sleep(0.05)
                _mouse_event(cg, 2, x, y, 0)  # leftMouseUp
            return {"ok": True, "output": f"คลิกเมาส์ ({mode}) ที่พิกัด ({int(x)}, {int(y)}) แล้ว"}

        if act_type == "gui_drag":
            import time as _time
            p1, p2 = [s.strip() for s in target.split("->", 1)]
            x1, y1 = [float(v.strip()) for v in p1.split(",", 1)]
            x2, y2 = [float(v.strip()) for v in p2.split(",", 1)]
            cg = _cg()
            _mouse_event(cg, 5, x1, y1)
            _time.sleep(0.05)
            _mouse_event(cg, 1, x1, y1, 0)
            for step in range(1, 11):
                ix = x1 + (x2 - x1) * (step / 10.0)
                iy = y1 + (y2 - y1) * (step / 10.0)
                _mouse_event(cg, 6, ix, iy, 0)  # leftMouseDragged
                _time.sleep(0.02)
            _mouse_event(cg, 2, x2, y2, 0)
            return {"ok": True, "output": f"ลากเมาส์จาก ({int(x1)},{int(y1)}) ไป ({int(x2)},{int(y2)}) แล้ว"}

        if act_type == "gui_type":
            escaped = target.replace("\\", "\\\\").replace('"', '\\"')
            script = f'tell application "System Events" to keystroke "{escaped}"'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
            return {
                "ok": res.returncode == 0,
                "output": "พิมพ์ข้อความลงหน้าจอแล้ว" if res.returncode == 0 else (res.stderr or "ต้องเปิดสิทธิ์ Accessibility"),
            }

        if act_type == "gui_hotkey":
            parts = [p.strip().lower() for p in target.split("+") if p.strip()]
            key = parts[-1] if parts else ""
            mods = []
            for m in parts[:-1]:
                if m in ("cmd", "command"):
                    mods.append("command down")
                elif m in ("shift",):
                    mods.append("shift down")
                elif m in ("opt", "option", "alt"):
                    mods.append("option down")
                elif m in ("ctrl", "control"):
                    mods.append("control down")
            mod_clause = f" using {{{', '.join(mods)}}}" if mods else ""
            script = f'tell application "System Events" to keystroke "{key}"{mod_clause}'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
            return {
                "ok": res.returncode == 0,
                "output": f"กดคีย์ลัด {target} แล้ว" if res.returncode == 0 else (res.stderr or "ต้องเปิดสิทธิ์ Accessibility"),
            }

        if act_type == "screenshot":
            out_file = os.path.expanduser(target if target != "screen" else "/tmp/agen_screen.png")
            res = subprocess.run(["screencapture", "-x", out_file], capture_output=True, text=True, timeout=10)
            return {
                "ok": res.returncode == 0,
                "image_path": out_file if res.returncode == 0 else "",
                "output": f"ถ่ายภาพหน้าจอไว้ที่ {out_file} แล้ว (ส่งภาพให้ AI วิเคราะห์)" if res.returncode == 0 else (res.stderr or "ถ่ายภาพหน้าจอไม่สำเร็จ"),
            }

        if act_type == "speak":
            speak_text(target)
            return {"ok": True, "output": f"พูดออกเสียงแล้ว: {target[:80]}"}

        return {"ok": False, "output": f"ไม่รองรับคำสั่งประเภท: {act_type}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "คำสั่งใช้เวลานานเกินกำหนด (Timeout)"}
    except Exception as e:
        return {"ok": False, "output": str(e)}


def speak_text(text: str) -> None:
    import re
    clean = re.sub(r"```[\s\S]*?```", "", text or "")
    clean = re.sub(r"`[^`]+`", "", clean)
    clean = re.sub(r"[*#_~>\[\]()]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()[:450]
    if not clean:
        return
    try:
        subprocess.run(["killall", "say"], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        has_thai = any("\u0e00" <= ch <= "\u0e7f" for ch in clean)
        cmd = ["say", "-v", "Kanya", clean] if has_thai else ["say", clean]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if has_thai:
            try:
                rc = proc.wait(timeout=0.35)
                if rc not in (None, 0):
                    subprocess.Popen(["say", clean], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                pass
    except Exception:
        pass
