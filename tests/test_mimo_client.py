import base64
import asyncio

import httpx
import pytest

from app import mimo_client


def test_extract_audio_accepts_nested_openai_audio_shape():
    data = {"choices": [{"message": {"audio": {"data": "abc123"}}}]}

    assert mimo_client._extract_audio_b64(data) == "abc123"


def test_extract_audio_strips_data_uri_prefix_before_decoding(monkeypatch):
    monkeypatch.setattr(mimo_client.config, "API_KEY", "tp-real")
    monkeypatch.setattr(mimo_client.config, "BASE_URL", "https://example.test")
    monkeypatch.setattr(mimo_client.config, "ENDPOINT", "/chat/completions")

    async def handler(request: httpx.Request) -> httpx.Response:
        encoded = base64.b64encode(b"audio").decode("ascii")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"audio": {"data": f"data:audio/wav;base64,{encoded}"}}}]},
        )

    transport = httpx.MockTransport(handler)

    async def run_synthesize():
        return await mimo_client.synthesize(
            "hello",
            base64.b64encode(b"sample").decode("ascii"),
            "audio/wav",
            "voice-model",
            transport=transport,
        )

    assert asyncio.run(run_synthesize()) == b"audio"


def test_synthesize_retries_read_timeout_once(monkeypatch):
    monkeypatch.setattr(mimo_client.config, "API_KEY", "tp-real")
    monkeypatch.setattr(mimo_client.config, "BASE_URL", "https://example.test")
    monkeypatch.setattr(mimo_client.config, "ENDPOINT", "/chat/completions")
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        encoded = base64.b64encode(b"audio").decode("ascii")
        return httpx.Response(200, json={"choices": [{"message": {"audio": {"data": encoded}}}]})

    transport = httpx.MockTransport(handler)

    async def run_synthesize():
        return await mimo_client.synthesize(
            "hello",
            base64.b64encode(b"sample").decode("ascii"),
            "audio/wav",
            "voice-model",
            transport=transport,
        )

    assert asyncio.run(run_synthesize()) == b"audio"
    assert attempts == 2


def test_synthesize_reports_request_error_type_when_message_is_empty(monkeypatch):
    monkeypatch.setattr(mimo_client.config, "API_KEY", "tp-real")
    monkeypatch.setattr(mimo_client.config, "BASE_URL", "https://example.test")
    monkeypatch.setattr(mimo_client.config, "ENDPOINT", "/chat/completions")

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("", request=request)

    transport = httpx.MockTransport(handler)

    async def run_synthesize():
        return await mimo_client.synthesize(
            "hello",
            base64.b64encode(b"sample").decode("ascii"),
            "audio/wav",
            "voice-model",
            transport=transport,
        )

    with pytest.raises(mimo_client.MimoError) as exc:
        asyncio.run(run_synthesize())

    assert exc.value.message == "连接小米 API 失败：ReadTimeout。"
