"""音色样本的本地存储（文件 + SQLite 双写）。"""
import base64
import json
import re
import shutil
import sqlite3
import time
import uuid
from pathlib import Path

from . import config

VOICE_ID_RE = re.compile(r"^[a-f0-9]{12}$")
DB_PATH = config.BASE_DIR / "data" / "app.db"


# ===== SQLite 初始化 =====

def init_db():
    """创建数据库表（幂等）。"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS voices (
                voice_id   TEXT PRIMARY KEY,
                ext        TEXT NOT NULL,
                mime       TEXT NOT NULL,
                original_name TEXT NOT NULL,
                bytes      INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                type      TEXT NOT NULL DEFAULT 'info',
                action    TEXT NOT NULL,
                detail    TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL DEFAULT (strftime('%s', 'now'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_history_created ON history(created_at DESC)")


def migrate_existing_voices():
    """首次运行：将磁盘上已有的 meta.json 导入数据库。"""
    if not config.VOICES_DIR.exists():
        return 0
    count = 0
    with sqlite3.connect(DB_PATH) as conn:
        for vdir in config.VOICES_DIR.iterdir():
            if not vdir.is_dir() or not is_valid_voice_id(vdir.name):
                continue
            meta = load_meta(vdir.name)
            if not meta:
                continue
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (meta["voice_id"], meta["ext"], meta["mime"],
                     meta.get("original_name") or f"sample.{meta['ext']}",
                     int(meta.get("bytes") or 0), int(meta.get("created_at") or 0)),
                )
                count += 1
            except sqlite3.Error:
                pass
    return count


def _get_conn():
    """获取数据库连接（每次新建，避免多线程问题）。"""
    return sqlite3.connect(DB_PATH)


# ===== 基础工具 =====

def new_voice_id() -> str:
    return uuid.uuid4().hex[:12]


def is_valid_voice_id(voice_id: str) -> bool:
    return bool(VOICE_ID_RE.fullmatch((voice_id or "").strip()))


def _voice_dir(voice_id: str) -> Path | None:
    voice_id = (voice_id or "").strip()
    if not is_valid_voice_id(voice_id):
        return None
    root = config.VOICES_DIR.resolve()
    target = (root / voice_id).resolve()
    if target == root or root not in target.parents:
        return None
    return target


def _safe_original_name(original_name: str, ext: str) -> str:
    name = Path(original_name or f"sample.{ext}").name
    name = name.replace("\\", "/").split("/")[-1].strip()
    return name or f"sample.{ext}"


# ===== 音色 CRUD =====

def save_sample(raw: bytes, ext: str, mime: str, original_name: str) -> dict:
    vid = new_voice_id()
    vdir = _voice_dir(vid)
    if vdir is None:
        raise ValueError("生成的音色 ID 无效。")
    vdir.mkdir(parents=True, exist_ok=True)
    sample_path = vdir / f"sample.{ext}"
    sample_path.write_bytes(raw)
    meta = {
        "voice_id": vid,
        "ext": ext,
        "mime": mime,
        "original_name": _safe_original_name(original_name, ext),
        "bytes": len(raw),
        "created_at": int(time.time()),
    }
    (vdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # 同步写入数据库
    try:
        with _get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (vid, ext, mime, meta["original_name"], meta["bytes"], meta["created_at"]),
            )
    except sqlite3.Error:
        pass
    return meta


def _load_meta_from_fs(voice_id: str) -> dict | None:
    vdir = _voice_dir(voice_id)
    if vdir is None:
        return None
    meta_path = vdir / "meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if meta.get("voice_id") and meta["voice_id"] != voice_id:
        return None
    meta.setdefault("voice_id", voice_id)
    return meta


def load_meta(voice_id: str) -> dict | None:
    if not is_valid_voice_id(voice_id):
        return None

    # 样本文件是事实来源，避免数据库索引漂移后指向不存在的扩展名。
    meta = _load_meta_from_fs(voice_id)
    if meta:
        return meta

    # 文件元数据缺失时，数据库可用于恢复仍存在的样本。
    try:
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT ext, mime, original_name, bytes, created_at FROM voices WHERE voice_id = ?",
                (voice_id,),
            ).fetchone()
            if row:
                return {
                    "voice_id": voice_id,
                    "ext": row[0],
                    "mime": row[1],
                    "original_name": row[2],
                    "bytes": row[3],
                    "created_at": row[4],
                }
    except sqlite3.Error:
        pass
    return None


def load_sample_b64(voice_id: str) -> tuple[str, str] | None:
    """返回 (base64字符串, mime)；找不到返回 None。"""
    meta = load_meta(voice_id)
    if not meta:
        return None
    vdir = _voice_dir(voice_id)
    if vdir is None:
        return None
    ext = meta.get("ext")
    if ext not in {"m4a", "mp3", "wav"}:
        return None
    sample_path = vdir / f"sample.{ext}"
    if not sample_path.exists():
        return None
    b64 = base64.b64encode(sample_path.read_bytes()).decode("ascii")
    return b64, meta.get("mime") or "audio/wav"


def replace_sample(voice_id: str, raw: bytes, ext: str, mime: str) -> dict:
    vdir = _voice_dir(voice_id)
    if vdir is None:
        raise ValueError("音色 ID 格式不正确。")
    meta = load_meta(voice_id)
    if not meta:
        raise FileNotFoundError("找不到该音色。")

    old_ext = meta.get("ext")
    if old_ext and old_ext != ext:
        old_path = vdir / f"sample.{old_ext}"
        if old_path.exists():
            old_path.unlink()

    (vdir / f"sample.{ext}").write_bytes(raw)
    meta["ext"] = ext
    meta["mime"] = mime
    meta["bytes"] = len(raw)
    (vdir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # 同步数据库
    try:
        with _get_conn() as conn:
            conn.execute(
                "UPDATE voices SET ext=?, mime=?, bytes=? WHERE voice_id=?",
                (ext, mime, meta["bytes"], voice_id),
            )
    except sqlite3.Error:
        pass
    return meta


def list_samples() -> list[dict]:
    """返回磁盘上实际可用的音色，并同步修复数据库索引。"""
    fs_voices = _list_samples_from_fs()
    for voice in fs_voices:
        try:
            with _get_conn() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (voice["voice_id"], voice["ext"], voice["mime"], voice["original_name"], voice["bytes"], voice["created_at"]),
                )
        except sqlite3.Error:
            pass
    return fs_voices


def _voice_sample_path(voice_id: str, ext: str) -> Path | None:
    vdir = _voice_dir(voice_id)
    if vdir is None:
        return None
    p = vdir / f"sample.{ext}"
    return p if p.exists() else None


def _list_samples_from_fs() -> list[dict]:
    """文件系统兜底：遍历目录读取 meta.json。"""
    voices = []
    if not config.VOICES_DIR.exists():
        return voices
    for vdir in config.VOICES_DIR.iterdir():
        if not vdir.is_dir() or not is_valid_voice_id(vdir.name):
            continue
        meta = load_meta(vdir.name)
        if not meta:
            continue
        ext = meta.get("ext")
        if ext not in {"m4a", "mp3", "wav"} or not (vdir / f"sample.{ext}").exists():
            continue
        voices.append({
            "voice_id": meta["voice_id"],
            "ext": ext,
            "mime": meta.get("mime") or "audio/wav",
            "original_name": meta.get("original_name") or f"sample.{ext}",
            "bytes": int(meta.get("bytes") or 0),
            "created_at": int(meta.get("created_at") or 0),
        })
    return sorted(voices, key=lambda item: item["created_at"], reverse=True)


def delete_sample(voice_id: str) -> bool:
    vdir = _voice_dir(voice_id)
    if vdir is None:
        return False
    deleted = False
    if vdir.exists():
        shutil.rmtree(vdir)
        deleted = True
    try:
        with _get_conn() as conn:
            cursor = conn.execute("DELETE FROM voices WHERE voice_id = ?", (voice_id,))
            deleted = deleted or cursor.rowcount > 0
    except sqlite3.Error:
        pass
    return deleted


# ===== 操作历史 CRUD =====

def add_history(entry_type: str, action: str, detail: str = "") -> None:
    """添加一条操作历史记录。"""
    try:
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO history (type, action, detail) VALUES (?, ?, ?)",
                (entry_type, action, detail[:500]),
            )
    except sqlite3.Error:
        pass


def list_history(limit: int = 50) -> list[dict]:
    """返回最近 N 条操作历史。"""
    try:
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, type, action, detail, created_at FROM history ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                {
                    "id": row[0],
                    "type": row[1],
                    "action": row[2],
                    "detail": row[3],
                    "created_at": row[4],
                }
                for row in rows
            ]
    except sqlite3.Error:
        return []


def clear_history() -> int:
    """清空所有历史记录，返回删除条数。"""
    try:
        with _get_conn() as conn:
            cursor = conn.execute("DELETE FROM history")
            return cursor.rowcount
    except sqlite3.Error:
        return 0
