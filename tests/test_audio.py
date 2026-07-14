import subprocess

import pytest

from app import audio


def test_normalize_for_mimo_returns_supported_formats_unchanged():
    assert audio.normalize_for_mimo(b"mp3", "mp3", "audio/mpeg") == (b"mp3", "mp3", "audio/mpeg")
    assert audio.normalize_for_mimo(b"wav", "wav", "audio/wav") == (b"wav", "wav", "audio/wav")


def test_normalize_for_mimo_converts_m4a_to_wav(monkeypatch):
    commands = []
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg.exe")

    def fake_run(command, capture_output, check):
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

    def fake_run(command, capture_output, check):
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
