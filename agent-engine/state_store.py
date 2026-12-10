import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import sqlite3
import time
from typing import Any, Dict, List, Optional

DB_PATH = os.environ.get("AGEN_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "agen_state.db"
)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]

DEFAULT_AGENTS = [
    ("claude", "Claude", "โค้ด & งานละเอียด"),
    ("gpt", "GPT", "วางแผน & JSON"),
    ("studio", "AI Studio", "บริบทยาว & สรุปงาน"),
    ("gemini", "Gemini", "ค้นข้อมูล & ตรวจทาน"),
]


class _PgCursorWrapper:
    def __init__(self, cur):
        self._cur = cur
        self.lastrowid = None

    def _adapt_sql(self, sql: str) -> tuple[str, bool]:
        s = sql.replace("?", "%s").strip()
        need_id = False
        if re.match(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", s, re.I):
            s = re.sub(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\s+", "INSERT INTO ", s, flags=re.I)
            s = s.rstrip(";") + " ON CONFLICT DO NOTHING"
        elif re.match(r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\s+user_settings\b", s, re.I):
            s = re.sub(r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\s+", "INSERT INTO ", s, flags=re.I)
            s = s.rstrip(";") + " ON CONFLICT (user_id, key) DO UPDATE SET value = EXCLUDED.value"
        elif re.match(r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\s+settings\b", s, re.I):
            s = re.sub(r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\s+", "INSERT INTO ", s, flags=re.I)
            s = s.rstrip(";") + " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
        elif re.match(r"^\s*INSERT\s+INTO\s+(users|projects|messages|plugins|memories|schedules)\b", s, re.I) and "ON CONFLICT" not in s.upper() and "RETURNING" not in s.upper():
            s = s.rstrip(";") + " RETURNING id"
            need_id = True
        return s, need_id

    def execute(self, sql: str, params=()):
        s, need_id = self._adapt_sql(sql)
        self._cur.execute(s, params)
        if need_id:
            row = self._cur.fetchone()
            if row:
                self.lastrowid = row["id"] if isinstance(row, dict) else row[0]
        return self

    def executemany(self, sql: str, seq):
        s, _ = self._adapt_sql(sql)
        s = re.sub(r"\s+RETURNING\s+id\s*$", "", s, flags=re.I)
        self._cur.executemany(s, seq)
        return self

    def fetchone(self):
        row = self._cur.fetchone()
        return _PgRow(row) if isinstance(row, dict) else row

    def fetchall(self):
        return [_PgRow(r) if isinstance(r, dict) else r for r in self._cur.fetchall()]


class _PgRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class _PgConnWrapper:
    def __init__(self, conn, pool: Optional[queue.Queue] = None):
        self._conn = conn
        self._pool = pool

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        broken = False
        try:
            if exc_type:
                self._conn.rollback()
            else:
                self._conn.commit()
        except Exception:
            broken = True
        if broken or self._conn.closed:
            try:
                self._conn.close()
            except Exception:
                pass
            return
        if self._pool is not None:
            try:
                self._pool.put_nowait(self._conn)
                return
            except queue.Full:
                pass
        try:
            self._conn.close()
        except Exception:
            pass

    def execute(self, sql: str, params=()):
        cur = _PgCursorWrapper(self._conn.cursor())
        return cur.execute(sql, params)

    def executemany(self, sql: str, seq):
        cur = _PgCursorWrapper(self._conn.cursor())
        return cur.executemany(sql, seq)

    def executescript(self, script: str):
        pg_sql = script.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        pg_sql = pg_sql.replace(" REAL ", " DOUBLE PRECISION ").replace(" REAL,", " DOUBLE PRECISION,")
        with self._conn.cursor() as cur:
            for stmt in pg_sql.split(";"):
                st = stmt.strip()
                if st:
                    cur.execute(st)


class StateStore:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.use_pg = bool(DATABASE_URL)
        self._pg_pool: queue.Queue = queue.Queue(maxsize=8)
        self._ensured_users: set[int] = set()
        self._init_db()

    def _new_pg_conn(self):
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(DATABASE_URL, row_factory=dict_row)

    def _conn(self):
        if self.use_pg:
            while True:
                try:
                    conn = self._pg_pool.get_nowait()
                    if not conn.closed:
                        try:
                            conn.execute("SELECT 1")
                            return _PgConnWrapper(conn, self._pg_pool)
                        except Exception:
                            try:
                                conn.close()
                            except Exception:
                                pass
                except queue.Empty:
                    break
            return _PgConnWrapper(self._new_pg_conn(), self._pg_pool)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_column(self, conn, table: str, col: str, ddl: str) -> None:
        if self.use_pg:
            return
        cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    PRIMARY KEY (user_id, key)
                );

                CREATE TABLE IF NOT EXISTS user_agents (
                    user_id INTEGER NOT NULL,
                    id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'READY',
                    cooldown_until REAL DEFAULT 0,
                    api_key TEXT DEFAULT '',
                    base_url TEXT DEFAULT '',
                    model TEXT DEFAULT '',
                    last_error TEXT DEFAULT '',
                    PRIMARY KEY (user_id, id)
                );

                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'READY',
                    cooldown_until REAL DEFAULT 0,
                    api_key TEXT DEFAULT '',
                    base_url TEXT DEFAULT '',
                    model TEXT DEFAULT '',
                    last_error TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'IDLE',
                    active_agent TEXT DEFAULT '',
                    paused_until REAL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    type TEXT NOT NULL,
                    agent_id TEXT DEFAULT '',
                    agent_name TEXT DEFAULT '',
                    content TEXT NOT NULL,
                    meta_json TEXT DEFAULT '{}',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shared_state (
                    project_id INTEGER PRIMARY KEY,
                    goal TEXT DEFAULT '',
                    checklist_json TEXT DEFAULT '[]',
                    handoff_summary TEXT DEFAULT '',
                    artifact_title TEXT DEFAULT 'output.py',
                    artifact_code TEXT DEFAULT '',
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS plugins (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    plugin_type TEXT NOT NULL DEFAULT 'prompt_skill',
                    endpoint_or_cmd TEXT DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    content TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL DEFAULT 60,
                    last_run_at REAL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );
                """
            )

            self._ensure_column(conn, "projects", "user_id", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "memories", "user_id", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "schedules", "user_id", "INTEGER NOT NULL DEFAULT 0")

            for ag_id, name, role in DEFAULT_AGENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO agents (id, name, role, status, cooldown_until)
                    VALUES (?, ?, ?, 'READY', 0)
                    """,
                    (ag_id, name, role),
                )

            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('demo_mode', 'true')"
            )

            p_count = conn.execute("SELECT COUNT(*) FROM plugins").fetchone()[0]
            if p_count == 0:
                now_p = time.time()
                starter_plugins = [
                    ("web_search", "ค้นหาข้อมูลและดึงเนื้อหาจาก URL/เว็บ", "webhook", "https://api.duckduckgo.com/?format=json", 1, now_p),
                    ("local_files", "อ่านและวิเคราะห์ไฟล์โค้ดในโฟลเดอร์งานบน Mac", "prompt_skill", "วิเคราะห์โครงสร้างไฟล์และโค้ดที่แนบมาอย่างละเอียด", 1, now_p),
                    ("line_webhook", "ส่งแจ้งเตือนสรุปงานเข้า LINE / Discord Webhook", "webhook", "", 0, now_p),
                ]
                conn.executemany(
                    """
                    INSERT INTO plugins (name, description, plugin_type, endpoint_or_cmd, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    starter_plugins,
                )

            has_mac = conn.execute("SELECT COUNT(*) FROM plugins WHERE name = 'mac_control'").fetchone()[0]
            if has_mac == 0:
                conn.execute(
                    """
                    INSERT INTO plugins (name, description, plugin_type, endpoint_or_cmd, enabled, created_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    ("mac_control", "ควบคุม MacBook (เปิดแอป, เปิดเว็บ, รันคำสั่ง, AppleScript)", "local_mac", "mac_controller.py", time.time()),
                )

            has_img = conn.execute("SELECT COUNT(*) FROM plugins WHERE name = 'image_gen'").fetchone()[0]
            if has_img == 0:
                conn.execute(
                    """
                    INSERT INTO plugins (name, description, plugin_type, endpoint_or_cmd, enabled, created_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    ("image_gen", "สร้างรูปภาพด้วย Gemini Image API และเปิดดูบน Mac", "local_image", "providers.py", time.time()),
                )

            extra_plugins = [
                ("notion", "ค้นหา แก้ไข สร้างหน้า/ฐานข้อมูล Notion (Midnight Trading Terminal & ความจำกลาง)", "prompt_skill", "ใช้โครงสร้าง Notion Database/Page และสรุปข้อมูลให้พร้อมซิงก์เข้า Notion Workspace"),
                ("supabase", "ออกแบบ Schema, SQL, Auth และเชื่อมต่อฐานข้อมูล Supabase จริง (รายรับรายจ่าย/สต๊อก)", "prompt_skill", "สร้างโค้ดเชื่อมต่อ Supabase Client, SQL Migration และ RLS Policy ให้พร้อมใช้งานจริง"),
                ("frontend_design", "ออกแบบ UI/UX งานรับจ้างเว็บให้สวยงาม ไม่ซ้ำเทมเพลต ขายงานได้ราคาสูง", "prompt_skill", "เน้นงานออกแบบเว็บระดับโปรดักชัน Typography, Color Palette, Layout เฉพาะตัว ไม่ใช้เทมเพลตสำเร็จรูป"),
                ("context7", "ดึงเอกสารและตัวอย่างโค้ดตรงเวอร์ชันล่าสุด ลดปัญหาโค้ดพังจาก API เวอร์ชันเก่า", "prompt_skill", "อ้างอิง Syntax และ API เวอร์ชันล่าสุดเสมอ ระบุเวอร์ชันแพ็กเกจให้ชัดเจน"),
                ("google_drive", "ค้นหา อ่าน และจัดระเบียบไฟล์งาน/เอกสารลูกค้าบน Google Drive ประหยัดพื้นที่ Mac", "prompt_skill", "ช่วยวางโครงสร้างโฟลเดอร์ ค้นหา และจัดการไฟล์เอกสารลูกค้าสำหรับ Google Drive"),
                ("canva", "ออกแบบสไลด์ พิทช์งาน และภาพประกอบวิดีโอ/คอนเทนต์บน Canva", "prompt_skill", "ช่วยคิดโครงสไลด์ พิทช์เด็ค ข้อความบนภาพ และองค์ประกอบภาพประกอบสำหรับทำต่อใน Canva"),
                ("tomorrow_weather", "เช็คสภาพอากาศ ฝน และค่า PM2.5 (Tomorrow.io) ก่อนออกรับงานส่งของ", "prompt_skill", "ตรวจสอบสภาพอากาศ ฝน และ PM2.5 (สามารถใช้ mac_action shell ดึงข้อมูลอากาศสดได้เมื่อผู้ใช้ถาม)"),
                ("browser_automation", "เปิดหน้าเว็บ ถ่ายภาพหน้าจอ กรอกฟอร์ม และทดสอบเว็บลูกค้าอัตโนมัติ (Playwright)", "prompt_skill", "เปิดเว็บทดสอบและเขียนสคริปต์ Playwright / mac_action เพื่อเทสเว็บลูกค้าก่อนส่งงาน"),
                ("voice_tts", "พูดออกเสียงคำตอบอัตโนมัติ (macOS Voice ภาษาไทย/อังกฤษ)", "local_voice", "mac_controller.py"),
            ]
            for pname, pdesc, ptype, pcmd in extra_plugins:
                exists = conn.execute("SELECT COUNT(*) FROM plugins WHERE name = ?", (pname,)).fetchone()[0]
                if exists == 0:
                    conn.execute(
                        """
                        INSERT INTO plugins (name, description, plugin_type, endpoint_or_cmd, enabled, created_at)
                        VALUES (?, ?, ?, ?, 1, ?)
                        """,
                        (pname, pdesc, ptype, pcmd, time.time()),
                    )

            count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            if count == 0:
                now = time.time()
                cur = conn.execute(
                    """
                    INSERT INTO projects (title, status, active_agent, created_at, updated_at)
                    VALUES (?, 'IDLE', '', ?, ?)
                    """,
                    ("World #1: ทีมคราฟต์ 4 AI", now, now),
                )
                pid = cur.lastrowid
                conn.execute(
                    """
                    INSERT INTO shared_state (project_id, goal, checklist_json, handoff_summary, artifact_title, artifact_code, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        "รันงานผลิตด้วยทีม AI 4 ตัวพร้อมส่งไม้ต่ออัตโนมัติ",
                        json.dumps(
                            [
                                {"text": "เชื่อมต่อคลังงานกลาง (SQLite)", "status": "done"},
                                {"text": "เปิดระบบสลับตัวเมื่อติด 429", "status": "done"},
                                {"text": "รอรับคำสั่งงานแรกจากคุณ", "status": "pending"},
                            ],
                            ensure_ascii=False,
                        ),
                        "ระบบพร้อมใช้งาน! พิมพ์สั่งงานด้านล่างได้เลย (เปิดโหมด Demo ไว้ให้ทดสอบก่อนใส่ API Key จริง)",
                        "welcome.py",
                        '# ระบบทีม 4 AI พร้อมทำงานบน macOS\n# กดปุ่ม SETTINGS เพื่อใส่ API Key จริง หรือกด PLUGINS เพื่อเพิ่มปลั๊กอิน\n\ndef start_production():\n    team = ["Claude", "GPT", "Google AI Studio", "Gemini"]\n    return f"Ready with {len(team)} agents"\n',
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO messages (project_id, type, agent_id, agent_name, content, meta_json, created_at)
                    VALUES (?, 'assistant', 'claude', 'Claude', ?, '{}', ?)
                    """,
                    (
                        pid,
                        "ยินดีต้อนรับสู่ **Agen Craft** ครับ! ทีม 4 AI (Claude, GPT, Google AI Studio, Gemini) พร้อมทำงานแล้ว กดปุ่ม `PLUGINS` หรือ `SETTINGS` ด้านซ้ายเพื่อจัดการปลั๊กอินและ API Key ได้เลยครับ",
                        now,
                    ),
                )

    def _hash_password(self, password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000
        ).hex()

    def register_user(self, email: str, password: str) -> Dict[str, Any]:
        norm_email = email.strip().lower()
        if not norm_email or "@" not in norm_email:
            raise ValueError("รูปแบบอีเมลไม่ถูกต้อง")
        if len(password) < 4:
            raise ValueError("รหัสผ่านต้องมีอย่างน้อย 4 ตัวอักษร")
        salt = secrets.token_hex(16)
        pw_hash = self._hash_password(password, salt)
        now = time.time()
        with self._conn() as conn:
            exists = conn.execute(
                "SELECT id FROM users WHERE email = ?", (norm_email,)
            ).fetchone()
            if exists:
                raise ValueError("อีเมลนี้มีบัญชีอยู่แล้ว กรุณากดเข้าสู่ระบบ")
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                (norm_email, pw_hash, salt, now),
            )
            uid = cur.lastrowid
            for ag_id, name, role in DEFAULT_AGENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO user_agents (user_id, id, name, role, status, cooldown_until)
                    VALUES (?, ?, ?, ?, 'READY', 0)
                    """,
                    (uid, ag_id, name, role),
                )
            conn.execute(
                "INSERT OR IGNORE INTO user_settings (user_id, key, value) VALUES (?, 'demo_mode', 'true')",
                (uid,),
            )
        self.create_project("Workspace #1 · Cloud Sync", user_id=uid)
        return {"id": uid, "email": norm_email}

    def verify_user(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        norm_email = email.strip().lower()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?", (norm_email,)
            ).fetchone()
        if not row:
            return None
        if not hmac.compare_digest(
            self._hash_password(password, row["salt"]), row["password_hash"]
        ):
            return None
        return {"id": row["id"], "email": row["email"]}

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        if user_id <= 0:
            return None
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, email, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row else None

    def _ensure_user_agents(self, user_id: int) -> None:
        if user_id <= 0 or user_id in self._ensured_users:
            return
        with self._conn() as conn:
            for ag_id, name, role in DEFAULT_AGENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO user_agents (user_id, id, name, role, status, cooldown_until)
                    VALUES (?, ?, ?, ?, 'READY', 0)
                    """,
                    (user_id, ag_id, name, role),
                )
        self._ensured_users.add(user_id)

    def get_setting(self, key: str, default: str = "", user_id: int = 0) -> str:
        with self._conn() as conn:
            if user_id > 0:
                row = conn.execute(
                    "SELECT value FROM user_settings WHERE user_id = ? AND key = ?",
                    (user_id, key),
                ).fetchone()
                if row:
                    return row["value"]
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str, user_id: int = 0) -> None:
        with self._conn() as conn:
            if user_id > 0:
                conn.execute(
                    "INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
                    (user_id, key, value),
                )
            else:
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value)
                )

    def refresh_expired_cooldowns(self, user_id: int = 0) -> None:
        now = time.time()
        with self._conn() as conn:
            if user_id > 0:
                conn.execute(
                    """
                    UPDATE user_agents
                    SET status = 'READY', cooldown_until = 0, last_error = ''
                    WHERE user_id = ? AND status = 'COOLDOWN' AND cooldown_until <= ?
                    """,
                    (user_id, now),
                )
            else:
                conn.execute(
                    """
                    UPDATE agents
                    SET status = 'READY', cooldown_until = 0, last_error = ''
                    WHERE status = 'COOLDOWN' AND cooldown_until <= ?
                    """,
                    (now,),
                )

    def get_agents(self, include_keys: bool = False, user_id: int = 0) -> List[Dict[str, Any]]:
        self._ensure_user_agents(user_id)
        self.refresh_expired_cooldowns(user_id)
        now = time.time()
        with self._conn() as conn:
            if user_id > 0:
                rows = conn.execute(
                    "SELECT * FROM user_agents WHERE user_id = ?", (user_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM agents").fetchall()
        result = []
        for r in rows:
            rem = max(0, int(round(r["cooldown_until"] - now))) if r["status"] == "COOLDOWN" else 0
            item = {
                "id": r["id"],
                "name": r["name"],
                "role": r["role"],
                "status": r["status"],
                "cooldown": rem,
                "cooldown_until": r["cooldown_until"],
                "has_key": bool(r["api_key"]),
                "base_url": r["base_url"] or "",
                "model": r["model"] or "",
                "last_error": r["last_error"] or "",
            }
            if include_keys:
                item["api_key"] = r["api_key"] or ""
            result.append(item)
        return result

    def get_agent_raw(self, agent_id: str, user_id: int = 0) -> Optional[Dict[str, Any]]:
        self._ensure_user_agents(user_id)
        with self._conn() as conn:
            if user_id > 0:
                row = conn.execute(
                    "SELECT * FROM user_agents WHERE user_id = ? AND id = ?",
                    (user_id, agent_id),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
            return dict(row) if row else None

    def update_agent_config(
        self, agent_id: str, api_key: str, base_url: str = "", model: str = "", user_id: int = 0
    ) -> None:
        self._ensure_user_agents(user_id)
        with self._conn() as conn:
            if user_id > 0:
                conn.execute(
                    """
                    UPDATE user_agents SET api_key = ?, base_url = ?, model = ?
                    WHERE user_id = ? AND id = ?
                    """,
                    (api_key.strip(), base_url.strip(), model.strip(), user_id, agent_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE agents SET api_key = ?, base_url = ?, model = ?
                    WHERE id = ?
                    """,
                    (api_key.strip(), base_url.strip(), model.strip(), agent_id),
                )

    def set_agent_status(
        self, agent_id: str, status: str, cooldown_until: float = 0, last_error: str = "", user_id: int = 0
    ) -> None:
        self._ensure_user_agents(user_id)
        with self._conn() as conn:
            if user_id > 0:
                conn.execute(
                    """
                    UPDATE user_agents
                    SET status = ?, cooldown_until = ?, last_error = ?
                    WHERE user_id = ? AND id = ?
                    """,
                    (status, cooldown_until, last_error, user_id, agent_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE agents
                    SET status = ?, cooldown_until = ?, last_error = ?
                    WHERE id = ?
                    """,
                    (status, cooldown_until, last_error, agent_id),
                )

    def list_projects(self, user_id: int = 0) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def create_project(self, title: str, user_id: int = 0) -> Dict[str, Any]:
        now = time.time()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO projects (user_id, title, status, active_agent, created_at, updated_at)
                VALUES (?, ?, 'IDLE', '', ?, ?)
                """,
                (user_id, title, now, now),
            )
            pid = cur.lastrowid
            conn.execute(
                """
                INSERT INTO shared_state (project_id, goal, checklist_json, handoff_summary, artifact_title, artifact_code, updated_at)
                VALUES (?, ?, '[]', '', 'output.txt', '', ?)
                """,
                (pid, title, now),
            )
        return self.get_project(pid)

    def get_project(self, project_id: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            if user_id is not None:
                proj = conn.execute(
                    "SELECT * FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)
                ).fetchone()
            else:
                proj = conn.execute(
                    "SELECT * FROM projects WHERE id = ?", (project_id,)
                ).fetchone()
            if not proj:
                return None
            msgs = conn.execute(
                "SELECT * FROM messages WHERE project_id = ? ORDER BY id ASC",
                (project_id,),
            ).fetchall()
            state = conn.execute(
                "SELECT * FROM shared_state WHERE project_id = ?", (project_id,)
            ).fetchone()

        proj_dict = dict(proj)
        proj_dict["messages"] = [
            {**dict(m), "meta": json.loads(m["meta_json"] or "{}")} for m in msgs
        ]
        if state:
            st = dict(state)
            st["checklist"] = json.loads(st["checklist_json"] or "[]")
            proj_dict["shared_state"] = st
        else:
            proj_dict["shared_state"] = None
        return proj_dict

    def update_project_status(
        self, project_id: int, status: str, active_agent: str = "", paused_until: float = 0
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE projects
                SET status = ?, active_agent = ?, paused_until = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, active_agent, paused_until, time.time(), project_id),
            )

    def add_message(
        self,
        project_id: int,
        msg_type: str,
        content: str,
        agent_id: str = "",
        agent_name: str = "",
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        now = time.time()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO messages (project_id, type, agent_id, agent_name, content, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    msg_type,
                    agent_id,
                    agent_name,
                    content,
                    json.dumps(meta or {}, ensure_ascii=False),
                    now,
                ),
            )
            conn.execute(
                "UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id)
            )

    def update_shared_state(
        self,
        project_id: int,
        goal: Optional[str] = None,
        checklist: Optional[List[Dict[str, str]]] = None,
        handoff_summary: Optional[str] = None,
        artifact_title: Optional[str] = None,
        artifact_code: Optional[str] = None,
    ) -> None:
        current = self.get_project(project_id)
        if not current or not current.get("shared_state"):
            return
        st = current["shared_state"]
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE shared_state
                SET goal = ?, checklist_json = ?, handoff_summary = ?, artifact_title = ?, artifact_code = ?, updated_at = ?
                WHERE project_id = ?
                """,
                (
                    goal if goal is not None else st["goal"],
                    json.dumps(checklist, ensure_ascii=False)
                    if checklist is not None
                    else st["checklist_json"],
                    handoff_summary if handoff_summary is not None else st["handoff_summary"],
                    artifact_title if artifact_title is not None else st["artifact_title"],
                    artifact_code if artifact_code is not None else st["artifact_code"],
                    time.time(),
                    project_id,
                ),
            )

    def rename_project(self, project_id: int, title: str, user_id: Optional[int] = None) -> None:
        with self._conn() as conn:
            if user_id is not None:
                conn.execute(
                    "UPDATE projects SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (title.strip() or "โปรเจกต์ไม่มีชื่อ", time.time(), project_id, user_id),
                )
            else:
                conn.execute(
                    "UPDATE projects SET title = ?, updated_at = ? WHERE id = ?",
                    (title.strip() or "โปรเจกต์ไม่มีชื่อ", time.time(), project_id),
                )

    def delete_project(self, project_id: int, user_id: Optional[int] = None) -> None:
        with self._conn() as conn:
            if user_id is not None:
                row = conn.execute(
                    "SELECT id FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)
                ).fetchone()
                if not row:
                    return
            conn.execute("DELETE FROM messages WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM shared_state WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    def list_plugins(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM plugins ORDER BY id ASC").fetchall()
        return [{**dict(r), "enabled": bool(r["enabled"])} for r in rows]

    def add_plugin(
        self, name: str, description: str, plugin_type: str, endpoint_or_cmd: str
    ) -> Dict[str, Any]:
        now = time.time()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO plugins (name, description, plugin_type, endpoint_or_cmd, enabled, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (name.strip(), description.strip(), plugin_type, endpoint_or_cmd.strip(), now),
            )
            pid = cur.lastrowid
            row = conn.execute("SELECT * FROM plugins WHERE id = ?", (pid,)).fetchone()
        return {**dict(row), "enabled": bool(row["enabled"])}

    def toggle_plugin(self, plugin_id: int, enabled: bool) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE plugins SET enabled = ? WHERE id = ?", (1 if enabled else 0, plugin_id)
            )

    def delete_plugin(self, plugin_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM plugins WHERE id = ?", (plugin_id,))

    def list_memories(self, user_id: int = 0) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM memories WHERE user_id = ? ORDER BY id DESC", (user_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def add_memory(self, content: str, user_id: int = 0) -> Dict[str, Any]:
        text = content.strip()
        if not text:
            return {}
        now = time.time()
        with self._conn() as conn:
            exists = conn.execute(
                "SELECT id FROM memories WHERE user_id = ? AND content = ?", (user_id, text)
            ).fetchone()
            if exists:
                row = conn.execute(
                    "SELECT * FROM memories WHERE id = ?", (exists["id"],)
                ).fetchone()
                return dict(row)
            cur = conn.execute(
                "INSERT INTO memories (user_id, content, created_at) VALUES (?, ?, ?)",
                (user_id, text, now),
            )
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)

    def delete_memory(self, memory_id: int, user_id: Optional[int] = None) -> None:
        with self._conn() as conn:
            if user_id is not None:
                conn.execute(
                    "DELETE FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id)
                )
            else:
                conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    def list_schedules(self, user_id: int = 0) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM schedules WHERE user_id = ? ORDER BY id DESC", (user_id,)
            ).fetchall()
        return [{**dict(r), "enabled": bool(r["enabled"])} for r in rows]

    def add_schedule(
        self, title: str, prompt: str, interval_minutes: int = 60, user_id: int = 0
    ) -> Dict[str, Any]:
        now = time.time()
        mins = max(1, int(interval_minutes))
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO schedules (user_id, title, prompt, interval_minutes, last_run_at, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (user_id, title.strip() or "งานตั้งเวลา", prompt.strip(), mins, now, now),
            )
            row = conn.execute(
                "SELECT * FROM schedules WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return {**dict(row), "enabled": bool(row["enabled"])}

    def mark_schedule_ran(self, schedule_id: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE schedules SET last_run_at = ? WHERE id = ?",
                (time.time(), schedule_id),
            )

    def delete_schedule(self, schedule_id: int, user_id: Optional[int] = None) -> None:
        with self._conn() as conn:
            if user_id is not None:
                conn.execute(
                    "DELETE FROM schedules WHERE id = ? AND user_id = ?", (schedule_id, user_id)
                )
            else:
                conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
