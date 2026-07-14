import json
import sqlite3

from app import storage


def test_save_sample_writes_unicode_metadata_as_utf8(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path)
    monkeypatch.setattr(storage, "new_voice_id", lambda: "abcdef123456")

    meta = storage.save_sample(
        b"voice-bytes",
        "wav",
        "audio/wav",
        r"C:\fake\中文❀样本.wav",
    )

    meta_path = tmp_path / "abcdef123456" / "meta.json"
    raw = meta_path.read_bytes()
    decoded = raw.decode("utf-8")
    saved = json.loads(decoded)

    assert meta["voice_id"] == "abcdef123456"
    assert saved["original_name"] == "中文❀样本.wav"
    assert (tmp_path / "abcdef123456" / "sample.wav").read_bytes() == b"voice-bytes"


def test_load_sample_rejects_path_traversal_voice_id(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path / "voices")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "meta.json").write_text(
        json.dumps({"ext": "wav", "mime": "audio/wav"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (outside / "sample.wav").write_bytes(b"outside-bytes")

    assert storage.load_meta("../outside") is None
    assert storage.load_sample_b64("../outside") is None


def test_delete_sample_removes_existing_voice_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path)
    vdir = tmp_path / "abcdef123456"
    vdir.mkdir()
    (vdir / "meta.json").write_text(
        json.dumps({"voice_id": "abcdef123456", "ext": "wav", "mime": "audio/wav"}),
        encoding="utf-8",
    )
    (vdir / "sample.wav").write_bytes(b"voice")

    assert storage.delete_sample("abcdef123456") is True
    assert not vdir.exists()


def test_list_samples_skips_incomplete_or_invalid_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path)
    good = tmp_path / "abcdef123456"
    good.mkdir()
    (good / "sample.m4a").write_bytes(b"voice")
    (good / "meta.json").write_text(
        json.dumps(
            {
                "voice_id": "abcdef123456",
                "ext": "m4a",
                "mime": "audio/mp4",
                "original_name": "demo.m4a",
                "bytes": 5,
                "created_at": 123,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    bad = tmp_path / "not-a-voice"
    bad.mkdir()
    (bad / "meta.json").write_text("{broken", encoding="utf-8")

    assert storage.list_samples() == [
        {
            "voice_id": "abcdef123456",
            "ext": "m4a",
            "mime": "audio/mp4",
            "original_name": "demo.m4a",
            "bytes": 5,
            "created_at": 123,
        }
    ]


def test_replace_sample_updates_audio_file_and_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path)
    vdir = tmp_path / "abcdef123456"
    vdir.mkdir()
    (vdir / "sample.m4a").write_bytes(b"old")
    (vdir / "meta.json").write_text(
        json.dumps(
            {
                "voice_id": "abcdef123456",
                "ext": "m4a",
                "mime": "audio/mp4",
                "original_name": "demo.m4a",
                "bytes": 3,
                "created_at": 123,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    updated = storage.replace_sample("abcdef123456", b"RIFFnewWAVE", "wav", "audio/wav")

    assert updated["ext"] == "wav"
    assert updated["mime"] == "audio/wav"
    assert updated["bytes"] == len(b"RIFFnewWAVE")
    assert (vdir / "sample.wav").read_bytes() == b"RIFFnewWAVE"
    assert not (vdir / "sample.m4a").exists()


def test_load_meta_prefers_file_metadata_over_stale_database(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "VOICES_DIR", tmp_path)
    voice_id = "abcdef123456"
    vdir = tmp_path / voice_id
    vdir.mkdir()
    (vdir / "sample.wav").write_bytes(b"RIFFnewWAVE")
    (vdir / "meta.json").write_text(
        json.dumps(
            {
                "voice_id": voice_id,
                "ext": "wav",
                "mime": "audio/wav",
                "original_name": "voice.wav",
                "bytes": 11,
                "created_at": 123,
            }
        ),
        encoding="utf-8",
    )
    with sqlite3.connect(storage.DB_PATH) as conn:
        conn.execute(
            "INSERT INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (voice_id, "m4a", "audio/mp4", "old.m4a", 3, 100),
        )

    assert storage.load_meta(voice_id)["ext"] == "wav"
    assert storage.list_samples()[0]["ext"] == "wav"


def test_list_samples_omits_database_only_voice():
    with sqlite3.connect(storage.DB_PATH) as conn:
        conn.execute(
            "INSERT INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("abcdef123456", "wav", "audio/wav", "missing.wav", 12, 123),
        )

    assert storage.list_samples() == []


def test_delete_sample_removes_database_only_voice():
    voice_id = "abcdef123456"
    with sqlite3.connect(storage.DB_PATH) as conn:
        conn.execute(
            "INSERT INTO voices (voice_id, ext, mime, original_name, bytes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (voice_id, "wav", "audio/wav", "missing.wav", 12, 123),
        )

    assert storage.delete_sample(voice_id) is True
    with sqlite3.connect(storage.DB_PATH) as conn:
        assert conn.execute("SELECT COUNT(*) FROM voices WHERE voice_id = ?", (voice_id,)).fetchone()[0] == 0
