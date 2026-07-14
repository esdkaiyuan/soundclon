"""把历史 m4a 音色样本转成小米 MiMo 支持的 wav。"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import storage  # noqa: E402
from app.audio import AudioConversionError, normalize_for_mimo  # noqa: E402


def main() -> int:
    converted = 0
    failed = 0
    for meta in storage.list_samples():
        if meta["ext"] != "m4a":
            continue
        voice_id = meta["voice_id"]
        sample_path = storage.config.VOICES_DIR / voice_id / "sample.m4a"
        try:
            raw, ext, mime = normalize_for_mimo(sample_path.read_bytes(), "m4a", meta["mime"])
            storage.replace_sample(voice_id, raw, ext, mime)
            print(f"converted {voice_id}: m4a -> wav")
            converted += 1
        except (OSError, AudioConversionError) as exc:
            print(f"failed {voice_id}: {exc}", file=sys.stderr)
            failed += 1
    print(f"done converted={converted} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
