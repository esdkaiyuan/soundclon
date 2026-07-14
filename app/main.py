"""声音复刻 DIY 平台 —— FastAPI 后端。

流程：
  1) /api/upload  上传样本 → 校验 → 存储 → 立刻用样本合成一段测试音频返回
  2) 用户试听满意后
  3) /api/tts     输入自定义文本 → 复用样本合成语音
"""
import asyncio
import base64
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, storage
from .audio import AudioConversionError, normalize_for_mimo
from .mimo_client import synthesize, MimoError

app = FastAPI(title="声音复刻 DIY 平台")
AUDIO_CONVERSION_SEMAPHORE = asyncio.Semaphore(2)

# 禁止缓存 HTML/CSS/JS，确保开发时永远拿到最新版本
@app.middleware("http")
async def no_cache_middleware(request, call_next):
    response = await call_next(request)
    if request.url.path.endswith((".html", ".css", ".js")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response

# 启动时初始化数据库并迁移已有音色
@app.on_event("startup")
def _on_startup():
    storage.init_db()
    migrated = storage.migrate_existing_voices()
    if migrated:
        print(f"[db] 迁移了 {migrated} 个已有音色到数据库")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

AUDIO_MIME_BY_FORMAT = {
    "m4a": "audio/mp4",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "webm": "audio/webm",
    "ogg": "audio/ogg",
}

HISTORY_TYPES = {"info", "clone", "tts", "error"}


def _detect_audio_type(filename: str, content_type: str | None) -> tuple[str, str] | None:
    mime = (content_type or "").lower().split(";", 1)[0].strip()
    if mime in config.ALLOWED_MIME:
        ext = config.ALLOWED_MIME[mime]
        return ext, AUDIO_MIME_BY_FORMAT.get(ext, mime)

    suffix = Path(filename or "").suffix.lower()
    if suffix == ".mp3":
        return "mp3", "audio/mpeg"
    if suffix == ".m4a":
        return "m4a", "audio/mp4"
    if suffix == ".wav":
        return "wav", "audio/wav"
    if suffix == ".webm":
        return "webm", "audio/webm"
    if suffix in {".ogg", ".oga"}:
        return "ogg", "audio/ogg"
    return None


def _looks_like_audio(raw: bytes, ext: str) -> bool:
    if ext == "m4a":
        return len(raw) >= 12 and raw[4:8] == b"ftyp"
    if ext == "wav":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    if ext == "mp3":
        return raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0)
    if ext == "webm":
        return len(raw) >= 4 and raw[:4] == b"\x1aE\xdf\xa3"
    if ext == "ogg":
        return len(raw) >= 4 and raw[:4] == b"OggS"
    return False


def _b64_audio_response(audio: bytes, fmt: str, extra: dict | None = None) -> JSONResponse:
    mime = AUDIO_MIME_BY_FORMAT.get(fmt, "application/octet-stream")
    body = {
        "ok": True,
        "audio_base64": base64.b64encode(audio).decode("ascii"),
        "mime": mime,
        "format": fmt,
    }
    if extra:
        body.update(extra)
    return JSONResponse(body)


async def _normalize_audio(raw: bytes, ext: str, mime: str, min_seconds: int = 0):
    if ext in {"mp3", "wav"}:
        return normalize_for_mimo(raw, ext, mime, min_seconds=min_seconds)
    try:
        await asyncio.wait_for(AUDIO_CONVERSION_SEMAPHORE.acquire(), timeout=0.1)
    except TimeoutError as exc:
        raise HTTPException(status_code=503, detail="音频转码任务繁忙，请稍后重试。") from exc
    try:
        return await asyncio.to_thread(normalize_for_mimo, raw, ext, mime, min_seconds=min_seconds)
    finally:
        AUDIO_CONVERSION_SEMAPHORE.release()


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "configured": config.is_configured(),
        "base_url": config.BASE_URL,
        "model_clone": config.MODEL_CLONE,
    }


@app.get("/api/voices")
async def voices():
    return {"ok": True, "voices": storage.list_samples()}


@app.delete("/api/voices/{voice_id}")
async def delete_voice(voice_id: str):
    if not storage.is_valid_voice_id(voice_id):
        raise HTTPException(status_code=400, detail="音色 ID 格式不正确。")
    if not storage.delete_sample(voice_id):
        raise HTTPException(status_code=404, detail="找不到该音色。")
    storage.add_history("clone", "删除音色", voice_id)
    return {"ok": True, "voice_id": voice_id}


# ===== 操作历史 API =====

@app.get("/api/history")
async def get_history(limit: int = 50):
    items = storage.list_history(limit)
    return {"ok": True, "items": items}


@app.post("/api/history")
async def create_history(payload: dict):
    entry_type = (payload.get("type") or "info").strip()
    action = (payload.get("action") or "").strip()
    detail = (payload.get("detail") or "").strip()
    if not action:
        raise HTTPException(status_code=400, detail="action 不能为空。")
    if entry_type not in HISTORY_TYPES:
        raise HTTPException(status_code=400, detail="不支持的历史记录类型。")
    if len(action) > 200:
        action = action[:200]
    storage.add_history(entry_type, action, detail)
    return {"ok": True}


@app.delete("/api/history")
async def clear_history():
    count = storage.clear_history()
    return {"ok": True, "deleted": count}


@app.post("/api/upload")
async def upload(
    file: UploadFile = File(...),
    test_text: str = Form(default=""),
    sample_source: str = Form(default="upload"),
):
    # —— 校验类型 ——
    detected = _detect_audio_type(file.filename or "", file.content_type)
    if not detected:
        raise HTTPException(
            status_code=400,
            detail=f"仅支持 mp3 / wav / m4a / webm / ogg 格式，当前为 {(file.content_type or '未知')}。",
        )
    ext, mime = detected

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="上传的文件为空。")
    if len(raw) > config.MAX_SAMPLE_BYTES:
        mb = config.MAX_SAMPLE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"样本过大，请控制在 {mb}MB 以内。")
    if not _looks_like_audio(raw, ext):
        raise HTTPException(status_code=400, detail="音频文件内容与格式不匹配，请重新选择 mp3、wav、m4a、webm 或 ogg 文件。")

    try:
        normalized_raw, normalized_ext, normalized_mime = await _normalize_audio(
            raw,
            ext,
            mime,
            min_seconds=20 if sample_source == "microphone" else 0,
        )
    except AudioConversionError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    # —— 存储 ——
    meta = storage.save_sample(
        normalized_raw,
        normalized_ext,
        normalized_mime,
        file.filename or f"sample.{ext}",
    )
    sample_b64 = base64.b64encode(normalized_raw).decode("ascii")

    # —— 立刻合成一段测试音频 ——
    text = (test_text or "").strip() or config.DEFAULT_TEST_TEXT
    try:
        audio = await synthesize(text, sample_b64, normalized_mime, config.MODEL_CLONE)
    except MimoError as e:
        # 样本已保存，返回 voice_id 但告知测试合成失败，便于前端重试
        return JSONResponse(
            status_code=502,
            content={
                "ok": False,
                "voice_id": meta["voice_id"],
                "error": e.message,
                "detail": e.raw,
            },
        )

    return _b64_audio_response(
        audio,
        config.AUDIO_FORMAT,
        extra={
            "voice_id": meta["voice_id"],
            "test_text": text,
            "sample_bytes": meta["bytes"],
        },
    )


@app.post("/api/tts")
async def tts(
    voice_id: str = Form(...),
    text: str = Form(...),
):
    voice_id = (voice_id or "").strip()
    if not storage.is_valid_voice_id(voice_id):
        raise HTTPException(status_code=400, detail="音色 ID 格式不正确。")

    text = (text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="请输入要合成的文本。")
    if len(text) > 5000:
        raise HTTPException(status_code=400, detail="文本过长，请控制在 5000 字以内。")

    loaded = storage.load_sample_b64(voice_id)
    if not loaded:
        raise HTTPException(status_code=404, detail="找不到该音色，请重新上传样本。")
    sample_b64, mime = loaded

    try:
        audio = await synthesize(text, sample_b64, mime, config.MODEL_TTS)
    except MimoError as e:
        return JSONResponse(
            status_code=502,
            content={"ok": False, "error": e.message, "detail": e.raw},
        )

    return _b64_audio_response(audio, config.AUDIO_FORMAT, extra={"voice_id": voice_id})


# —— 前端静态资源（放在路由之后，避免覆盖 /api）——
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
