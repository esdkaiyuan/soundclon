import base64
import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main


def test_b64_audio_response_uses_format_specific_mime():
    response = main._b64_audio_response(b"mp3-data", "mp3")

    assert response.status_code == 200
    body = json.loads(response.body)
    assert body["mime"] == "audio/mpeg"
    assert body["format"] == "mp3"
    assert response.media_type == "application/json"


def test_upload_accepts_octet_stream_when_filename_has_audio_extension(tmp_path, monkeypatch):
    monkeypatch.setattr(main.storage.config, "VOICES_DIR", tmp_path)
    monkeypatch.setattr(main.config, "API_KEY", "tp-real")

    async def fake_synthesize(text, sample_b64, mime, model):
        assert mime == "audio/wav"
        assert base64.b64decode(sample_b64) == b"RIFF----WAVEfmt "
        return b"audio"

    monkeypatch.setattr(main, "synthesize", fake_synthesize)
    client = TestClient(main.app)

    response = client.post(
        "/api/upload",
        files={"file": ("中文❀样本.wav", b"RIFF----WAVEfmt ", "application/octet-stream")},
        data={"test_text": "hello"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["mime"] == "audio/wav"


def test_upload_accepts_m4a_file(tmp_path, monkeypatch):
    monkeypatch.setattr(main.storage.config, "VOICES_DIR", tmp_path)
    monkeypatch.setattr(main.config, "API_KEY", "tp-real")

    def fake_normalize(raw, ext, mime, **kwargs):
        assert ext == "m4a"
        assert mime == "audio/mp4"
        assert raw.startswith(b"\x00\x00\x00\x18ftypM4A ")
        return b"RIFFconvertedWAVE", "wav", "audio/wav"

    async def fake_synthesize(text, sample_b64, mime, model):
        assert mime == "audio/wav"
        assert base64.b64decode(sample_b64) == b"RIFFconvertedWAVE"
        return b"audio"

    monkeypatch.setattr(main, "normalize_for_mimo", fake_normalize)
    monkeypatch.setattr(main, "synthesize", fake_synthesize)
    client = TestClient(main.app)

    response = client.post(
        "/api/upload",
        files={"file": ("voice.m4a", b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00", "audio/mp4")},
        data={"test_text": "hello"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["voice_id"]
    assert (tmp_path / body["voice_id"] / "sample.wav").read_bytes() == b"RIFFconvertedWAVE"


def test_upload_returns_clear_error_when_m4a_conversion_fails(monkeypatch):
    def fake_normalize(raw, ext, mime, **kwargs):
        raise main.AudioConversionError("m4a 转码失败，请换用 mp3 或 wav 文件。")

    monkeypatch.setattr(main, "normalize_for_mimo", fake_normalize)
    client = TestClient(main.app)

    response = client.post(
        "/api/upload",
        files={"file": ("voice.m4a", b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00", "audio/mp4")},
        data={"test_text": "hello"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "m4a 转码失败，请换用 mp3 或 wav 文件。"


def test_upload_rejects_file_when_content_does_not_match_audio_extension():
    client = TestClient(main.app)

    response = client.post(
        "/api/upload",
        files={"file": ("fake.wav", b"not really a wav file", "audio/wav")},
        data={"test_text": "hello"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "音频文件内容与格式不匹配，请重新选择 mp3、wav、m4a、webm 或 ogg 文件。"


def test_tts_rejects_invalid_voice_id_before_storage_lookup():
    client = TestClient(main.app)

    response = client.post("/api/tts", data={"voice_id": "../outside", "text": "hello"})

    assert response.status_code == 400
    assert response.json()["detail"] == "音色 ID 格式不正确。"


def test_history_rejects_unknown_type():
    client = TestClient(main.app)

    response = client.post(
        "/api/history",
        json={"type": 'x\"><img src=x onerror=alert(1)>', "action": "unsafe"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "不支持的历史记录类型。"


def test_detect_audio_type_accepts_browser_recording_formats():
    assert main._detect_audio_type("recording.webm", "audio/webm;codecs=opus") == ("webm", "audio/webm")
    assert main._detect_audio_type("recording.ogg", "audio/ogg") == ("ogg", "audio/ogg")


def test_audio_signature_accepts_webm_and_ogg():
    assert main._looks_like_audio(b"\x1aE\xdf\xa3webm", "webm") is True
    assert main._looks_like_audio(b"OggSrecording", "ogg") is True


def test_upload_runs_blocking_audio_conversion_off_event_loop():
    source = Path(main.__file__).read_text(encoding="utf-8")

    assert "await asyncio.to_thread(normalize_for_mimo" in source


def test_audio_conversion_returns_503_when_capacity_is_exhausted(monkeypatch):
    monkeypatch.setattr(main, "AUDIO_CONVERSION_SEMAPHORE", asyncio.Semaphore(0))

    async def run():
        await main._normalize_audio(b"OggSrecording", "ogg", "audio/ogg", min_seconds=20)

    with pytest.raises(main.HTTPException) as exc:
        asyncio.run(run())

    assert exc.value.status_code == 503


def test_upload_accepts_microphone_source_field():
    source = Path(main.__file__).read_text(encoding="utf-8")

    assert 'sample_source: str = Form(default="upload")' in source
    assert 'min_seconds=20 if sample_source == "microphone" else 0' in source
