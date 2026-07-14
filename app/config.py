"""集中读取环境变量配置。所有可能因 API 文档差异而变动的项都在这里。"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _clean(v: str) -> str:
    return (v or "").strip()


API_KEY = _clean(os.getenv("MIMO_API_KEY"))
BASE_URL = _clean(os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1")).rstrip("/")
ENDPOINT = _clean(os.getenv("MIMO_ENDPOINT", "/chat/completions"))
if not ENDPOINT.startswith("/"):
    ENDPOINT = "/" + ENDPOINT

AUTH_HEADER = _clean(os.getenv("MIMO_AUTH_HEADER", "api-key")) or "api-key"
AUTH_SCHEME = _clean(os.getenv("MIMO_AUTH_SCHEME"))  # 例如 "Bearer"，留空则直接放 key

MODEL_CLONE = _clean(os.getenv("MIMO_MODEL_CLONE", "mimo-v2.5-tts-voiceclone"))
MODEL_TTS = _clean(os.getenv("MIMO_MODEL_TTS", "mimo-v2.5-tts-voiceclone"))
AUDIO_FORMAT = _clean(os.getenv("MIMO_AUDIO_FORMAT", "wav")) or "wav"

# 音频限制（来自小米 MiMo 文档）
MAX_SAMPLE_BYTES = 10 * 1024 * 1024  # base64 前的原始上限放宽到 10MB
ALLOWED_MIME = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "application/ogg": "ogg",
}

VOICES_DIR = BASE_DIR / "data" / "voices"
VOICES_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_TEST_TEXT = "你好，这是用我的声音克隆出来的测试音频。如果听起来自然，就可以开始自定义文本啦。"


def auth_value() -> str:
    return f"{AUTH_SCHEME} {API_KEY}".strip() if AUTH_SCHEME else API_KEY


def is_configured() -> bool:
    return bool(API_KEY) and not API_KEY.startswith("tp-your-key")
