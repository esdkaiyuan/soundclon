"""音频格式处理。

小米 MiMo voiceclone 目前只接受 mp3 / wav 作为样本。m4a 和浏览器
录音常见的 webm / ogg 会先用本机 ffmpeg 转成 wav，再交给存储和 API 调用。
"""
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from . import config


class AudioConversionError(Exception):
    """用户可读的音频转换错误。"""


def normalize_for_mimo(raw: bytes, ext: str, mime: str, min_seconds: int = 0) -> tuple[bytes, str, str]:
    if ext in {"mp3", "wav"}:
        return raw, ext, mime
    if ext not in {"m4a", "webm", "ogg"}:
        raise AudioConversionError("不支持的音频格式，请换用 mp3、wav、m4a、webm 或 ogg 文件。")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        if ext == "m4a":
            raise AudioConversionError("m4a 转码失败：未找到 ffmpeg，请换用 mp3 或 wav 文件。")
        raise AudioConversionError("浏览器录音转码失败：服务器未安装 ffmpeg，请改用 mp3 或 wav 文件。")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        src = temp / f"sample.{ext}"
        dst = temp / "sample.wav"
        src.write_bytes(raw)
        command = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-i",
            str(src),
            "-t",
            "30",
            "-ac",
            "1",
            "-ar",
            "24000",
            str(dst),
        ]
        try:
            subprocess.run(command, capture_output=True, check=True, timeout=45)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            label = "m4a " if ext == "m4a" else "浏览器录音"
            raise AudioConversionError(f"{label}转码失败，请换用 mp3 或 wav 文件。") from exc

        if min_seconds and dst.exists():
            try:
                with wave.open(str(dst), "rb") as wav:
                    duration = wav.getnframes() / max(wav.getframerate(), 1)
            except (OSError, wave.Error) as exc:
                raise AudioConversionError("无法读取转码后的录音，请重新录制。") from exc
            if duration < min_seconds:
                raise AudioConversionError(f"录音不足 {min_seconds} 秒，请重新录制。")

        converted = dst.read_bytes() if dst.exists() else b""
        if not converted:
            label = "m4a " if ext == "m4a" else "浏览器录音"
            raise AudioConversionError(f"{label}转码失败，请换用 mp3 或 wav 文件。")
        if len(converted) > config.MAX_SAMPLE_BYTES:
            raise AudioConversionError("转码后的音频过大，请将录音控制在 30 秒以内。")
        return converted, "wav", "audio/wav"
