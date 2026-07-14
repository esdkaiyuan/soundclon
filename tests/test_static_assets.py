from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_index_declares_a_favicon():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    assert 'rel="icon"' in html


def test_mobile_toast_clears_the_bottom_navigation():
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    mobile_rules = css.split("@media (max-width:720px)", 1)[1]

    assert ".toast" in mobile_rules
    assert "bottom:" in mobile_rules.split(".toast", 1)[1]


def test_delete_voice_does_not_duplicate_backend_history():
    javascript = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    delete_handler = javascript.split("// ---------- 音色列表事件 ----------", 1)[1]
    delete_handler = delete_handler.split("// ---------- 步骤1：上传 ----------", 1)[0]

    assert "addHistory('clone', '删除音色', voiceId);" not in delete_handler


def test_history_type_is_mapped_to_a_safe_css_class():
    javascript = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "const safeType" in javascript
    assert "type-' + safeType" in javascript


def test_linux_launcher_is_local_only_without_reload():
    launcher = (ROOT / "run.sh").read_text(encoding="utf-8")

    assert "--host 127.0.0.1" in launcher
    assert "--reload" not in launcher


def test_upload_page_contains_microphone_recorder_controls():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    for control_id in (
        "record-start",
        "record-stop",
        "record-timer",
        "record-audio",
        "record-reset",
        "record-idle",
        "record-active",
        "record-complete",
    ):
        assert f'id="{control_id}"' in html


def test_recording_inputs_use_two_columns_and_stack_on_mobile():
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    mobile_rules = css.split("@media (max-width:720px)", 1)[1]

    assert ".input-options" in css
    assert "grid-template-columns:repeat(2" in css.replace(" ", "")
    assert ".input-options" in mobile_rules
    assert "grid-template-columns:1fr" in mobile_rules.replace(" ", "")


def test_microphone_recorder_enforces_duration_and_reuses_upload_state():
    javascript = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "RECORD_MIN_SECONDS = 20" in javascript
    assert "RECORD_MAX_SECONDS = 30" in javascript
    assert "navigator.mediaDevices" in javascript
    assert "MediaRecorder" in javascript
    assert "state.file = new File" in javascript
    assert "track.stop()" in javascript
    assert "recordElapsed >= RECORD_MAX_SECONDS" in javascript
    assert "window.isSecureContext" in javascript


def test_microphone_recorder_cancels_pending_and_unsafe_lifecycle_states():
    javascript = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "recordRequestId" in javascript
    assert "requestId !== recordRequestId" in javascript
    assert "mediaRecorder.onstop = finishRecording" in javascript
    assert "mediaRecorder.addEventListener('stop'" not in javascript
    assert "actualElapsed < RECORD_MIN_SECONDS" in javascript
    assert "visibilitychange" in javascript
    assert "pagehide" in javascript
    assert "document.hidden || requestId !== recordRequestId" in javascript
    assert "mediaRecorder.onstop = null" in javascript
    assert 'fd.append("sample_source", state.inputSource)' in javascript
