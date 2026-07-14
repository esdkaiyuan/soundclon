"""音频格式处理。

小米 MiMo voiceclone 目前只接受 mp3 / wav 作为样本。前端允许 m4a
上传时，这里先用本机 ffmpeg 转成 wav，再交给存储和 API 调用。
"""
import shutil
import subprocess
import tempfile
from pathlib import Path


class AudioConversionError(Exception):
    """用户可读的音频转换错误。"""


def normalize_for_mimo(raw: bytes, ext: str, mime: str) -> tuple[bytes, str, str]:
    if ext in {"mp3", "wav"}:
        return raw, ext, mime
    if ext != "m4a":
        raise AudioConversionError("不支持的音频格式，请换用 mp3、wav 或 m4a 文件。")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioConversionError("m4a 转码失败：未找到 ffmpeg，请换用 mp3 或 wav 文件。")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        src = temp / "sample.m4a"
        dst = temp / "sample.wav"
        src.write_bytes(raw)
        command = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            "24000",
            str(dst),
        ]
        try:
            subprocess.run(command, capture_output=True, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise AudioConversionError("m4a 转码失败，请换用 mp3 或 wav 文件。") from exc

        converted = dst.read_bytes() if dst.exists() else b""
        if not converted:
            raise AudioConversionError("m4a 转码失败，请换用 mp3 或 wav 文件。")
        return converted, "wav", "audio/wav"
