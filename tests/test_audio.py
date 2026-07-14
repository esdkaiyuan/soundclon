import subprocess
import wave

import pytest

from app import audio


def test_normalize_for_mimo_returns_supported_formats_unchanged():
    assert audio.normalize_for_mimo(b"mp3", "mp3", "audio/mpeg") == (b"mp3", "mp3", "audio/mpeg")
    assert audio.normalize_for_mimo(b"wav", "wav", "audio/wav") == (b"wav", "wav", "audio/wav")


def test_normalize_for_mimo_converts_m4a_to_wav(monkeypatch):
    commands = []
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg.exe")

    def fake_run(command, capture_output, check, timeout):
        commands.append(command)
        output_path = command[-1]
        with open(output_path, "wb") as f:
            f.write(b"RIFFconvertedWAVE")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(audio.subprocess, "run", fake_run)

    raw, ext, mime = audio.normalize_for_mimo(b"m4a-bytes", "m4a", "audio/mp4")

    assert raw == b"RIFFconvertedWAVE"
    assert ext == "wav"
    assert mime == "audio/wav"
    assert commands
    assert commands[0][0] == "ffmpeg.exe"


def test_normalize_for_mimo_raises_clear_error_without_ffmpeg(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda name: None)

    with pytest.raises(audio.AudioConversionError) as exc:
        audio.normalize_for_mimo(b"m4a-bytes", "m4a", "audio/mp4")

    assert str(exc.value) == "m4a 转码失败：未找到 ffmpeg，请换用 mp3 或 wav 文件。"


@pytest.mark.parametrize(
    ("ext", "mime"),
    [("webm", "audio/webm"), ("ogg", "audio/ogg")],
)
def test_normalize_for_mimo_converts_browser_recordings_to_wav(monkeypatch, ext, mime):
    commands = []
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg.exe")

    def fake_run(command, capture_output, check, timeout):
        commands.append(command)
        with open(command[-1], "wb") as output:
            output.write(b"RIFFconvertedWAVE")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(audio.subprocess, "run", fake_run)

    raw, normalized_ext, normalized_mime = audio.normalize_for_mimo(b"recording", ext, mime)

    assert raw == b"RIFFconvertedWAVE"
    assert normalized_ext == "wav"
    assert normalized_mime == "audio/wav"
    assert commands[0][0] == "ffmpeg.exe"


def test_browser_recording_conversion_limits_ffmpeg_resources(monkeypatch):
    calls = []
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg")

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        with open(command[-1], "wb") as output:
            output.write(b"RIFFconvertedWAVE")

    monkeypatch.setattr(audio.subprocess, "run", fake_run)

    audio.normalize_for_mimo(b"recording", "webm", "audio/webm")

    command, kwargs = calls[0]
    assert "-nostdin" in command
    assert command[command.index("-t") + 1] == "30"
    assert kwargs["timeout"] == 45


def test_conversion_rejects_oversized_normalized_audio(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(audio.config, "MAX_SAMPLE_BYTES", 12)

    def fake_run(command, **kwargs):
        with open(command[-1], "wb") as output:
            output.write(b"RIFFtoo-large-WAVE")

    monkeypatch.setattr(audio.subprocess, "run", fake_run)

    with pytest.raises(audio.AudioConversionError, match="转码后的音频过大"):
        audio.normalize_for_mimo(b"recording", "ogg", "audio/ogg")


def test_microphone_conversion_rejects_audio_shorter_than_20_seconds(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg")

    def fake_run(command, **kwargs):
        with wave.open(command[-1], "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(24000)
            output.writeframes(b"\0\0" * 24000 * 10)

    monkeypatch.setattr(audio.subprocess, "run", fake_run)

    with pytest.raises(audio.AudioConversionError, match="录音不足 20 秒"):
        audio.normalize_for_mimo(b"recording", "webm", "audio/webm", min_seconds=20)
