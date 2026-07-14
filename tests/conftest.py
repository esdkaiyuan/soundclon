import pytest


@pytest.fixture(autouse=True)
def isolate_storage(tmp_path, monkeypatch):
    from app import storage

    voices_dir = tmp_path / "voices"
    voices_dir.mkdir()
    monkeypatch.setattr(storage.config, "VOICES_DIR", voices_dir)
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "app.db")
    storage.init_db()
