"""小米 MiMo (TokenPlan) 声音复刻 / TTS 客户端。

小米 MiMo 没有独立的「建音色」接口：克隆与合成是同一次 chat/completions 调用，
每次合成都需带上音频样本。本客户端封装这次调用，并对响应做容错解析。
"""
import base64
import binascii
import asyncio
import httpx

from . import config


class MimoError(Exception):
    """对外暴露的、可读的错误信息。"""

    def __init__(self, message: str, status: int | None = None, raw: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.raw = raw


RETRYABLE_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError)


def _headers() -> dict:
    return {
        config.AUTH_HEADER: config.auth_value(),
        "Content-Type": "application/json",
    }


def _request_error_message(error: httpx.RequestError) -> str:
    detail = str(error).strip() or type(error).__name__
    return f"连接小米 API 失败：{detail}。"


def _voice_data_uri(sample_b64: str, mime: str) -> str:
    """构造 data:<mime>;base64,<...>，小米复刻要求带 MIME 前缀。"""
    return f"data:{mime};base64,{sample_b64}"


def _extract_audio_b64(data: dict) -> str:
    """从响应里尽量稳健地取出 base64 音频。

    主路径: choices[0].message.audio.data （小米文档格式）
    兜底: 兼容个别中转把音频放在别处的情况。
    """
    try:
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            audio = msg.get("audio") or {}
            if isinstance(audio, dict) and audio.get("data"):
                return audio["data"]
            # 个别实现把 base64 直接放在 content
            if isinstance(msg.get("content"), str) and len(msg["content"]) > 256:
                return msg["content"]
    except (AttributeError, IndexError, TypeError):
        pass
    # 顶层兜底字段
    for key in ("audio", "data", "audio_data"):
        v = data.get(key)
        if isinstance(v, str) and len(v) > 256:
            return v
        if isinstance(v, dict) and isinstance(v.get("data"), str):
            return v["data"]
    raise MimoError("无法从 API 响应中解析出音频数据，响应结构可能与预期不符。",
                    raw=str(data)[:800])


def _strip_data_uri(b64: str) -> str:
    """若返回值带 data:...;base64, 前缀则去掉。"""
    if b64.startswith("data:") and "," in b64:
        return b64.split(",", 1)[1]
    return b64


async def synthesize(
    text: str,
    sample_b64: str,
    mime: str,
    model: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """调用一次复刻+合成，返回解码后的音频二进制。"""
    if not config.is_configured():
        raise MimoError("尚未配置有效的 API Key，请在 .env 中填入 MIMO_API_KEY。")

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": ""},          # 风格指令，留空
            {"role": "assistant", "content": text},   # 待合成文本
        ],
        "audio": {
            "format": config.AUDIO_FORMAT,
            "voice": _voice_data_uri(sample_b64, mime),
        },
    }

    url = config.BASE_URL + config.ENDPOINT
    try:
        async with httpx.AsyncClient(timeout=120, transport=transport) as client:
            last_error: httpx.RequestError | None = None
            for attempt in range(2):
                try:
                    resp = await client.post(url, headers=_headers(), json=payload)
                    break
                except RETRYABLE_ERRORS as e:
                    last_error = e
                    if attempt == 1:
                        raise
                    await asyncio.sleep(0.6)
            else:
                raise last_error or httpx.RequestError("请求未完成")
    except httpx.RequestError as e:
        raise MimoError(_request_error_message(e)) from e

    if resp.status_code == 401 or resp.status_code == 403:
        raise MimoError("鉴权失败（401/403）：API Key 可能无效，或鉴权 header 名称不对。"
                        "请检查 .env 里的 MIMO_API_KEY / MIMO_AUTH_HEADER。",
                        status=resp.status_code, raw=resp.text[:500])
    if resp.status_code == 429:
        raise MimoError("触发限流（429），请稍后重试。", status=429, raw=resp.text[:300])
    if resp.status_code >= 400:
        raise MimoError(f"小米 API 返回错误 {resp.status_code}。",
                        status=resp.status_code, raw=resp.text[:800])

    try:
        data = resp.json()
    except ValueError as e:
        raise MimoError("API 返回的不是合法 JSON。", raw=resp.text[:500]) from e

    audio_b64 = _strip_data_uri(_extract_audio_b64(data))
    try:
        return base64.b64decode(audio_b64)
    except (binascii.Error, ValueError) as e:
        raise MimoError("音频 base64 解码失败。") from e
