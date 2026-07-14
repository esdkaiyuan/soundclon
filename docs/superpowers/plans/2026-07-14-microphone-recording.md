# Microphone Recording Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a 20–30 second browser microphone recorder beside file upload and feed the result through the existing voice-clone and TTS workflow.

**Architecture:** MediaRecorder creates a browser-native WebM/Ogg recording and assigns it to the existing `state.file`. FastAPI recognizes WebM/Ogg, validates their signatures, converts them through the existing ffmpeg normalization boundary, and continues through the current `/api/upload` route.

**Tech Stack:** FastAPI, vanilla JavaScript MediaRecorder/GetUserMedia, HTML/CSS, ffmpeg, pytest, Edge DevTools Protocol.

---

### Task 1: Accept recorded browser formats

**Files:**
- Modify: `app/config.py`
- Modify: `app/main.py`
- Modify: `app/audio.py`
- Test: `tests/test_audio.py`
- Test: `tests/test_main.py`

- [ ] **Step 1: Write failing format tests**

Add tests asserting that `audio/webm` and `audio/ogg` are detected, EBML and OggS signatures pass validation, and both formats are passed to ffmpeg and returned as WAV.

```python
def test_normalize_for_mimo_converts_browser_recording(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda name: "ffmpeg")
    # fake subprocess writes a RIFF/WAVE output
    raw, ext, mime = audio.normalize_for_mimo(b"recording", "webm", "audio/webm")
    assert (ext, mime) == ("wav", "audio/wav")
```

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_audio.py tests/test_main.py -q`

Expected: failures because WebM/Ogg are unsupported.

- [ ] **Step 3: Implement minimal backend support**

Extend `ALLOWED_MIME`, `AUDIO_MIME_BY_FORMAT`, `_detect_audio_type`, `_looks_like_audio`, and `normalize_for_mimo`. Use the same ffmpeg command already used for m4a and keep mp3/wav unchanged.

```python
CONVERTIBLE_EXTENSIONS = {"m4a", "webm", "ogg"}
```

- [ ] **Step 4: Verify GREEN**

Run: `python -m pytest tests/test_audio.py tests/test_main.py -q`

Expected: all focused tests pass.

- [ ] **Step 5: Commit**

```bash
git add app/config.py app/main.py app/audio.py tests/test_audio.py tests/test_main.py
git commit -m "feat: accept browser microphone recordings"
```

### Task 2: Add recorder markup and responsive layout

**Files:**
- Modify: `static/index.html`
- Modify: `static/style.css`
- Test: `tests/test_static_assets.py`

- [ ] **Step 1: Write failing static contract tests**

Assert the page includes `record-start`, `record-stop`, `record-timer`, `record-audio`, and `record-reset`, and that CSS defines a two-column input layout with a mobile one-column override.

```python
assert 'id="record-start"' in html
assert 'id="record-stop"' in html
assert ".input-options" in css
```

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_static_assets.py -q`

Expected: recorder control assertions fail.

- [ ] **Step 3: Implement markup and CSS**

Place upload and recording panels inside `.input-options`. Add idle, recording, and completed states, local playback, timer, stop, and reset controls. At `max-width:720px`, switch to one column.

- [ ] **Step 4: Verify GREEN**

Run: `python -m pytest tests/test_static_assets.py -q`

Expected: static contract tests pass.

- [ ] **Step 5: Commit**

```bash
git add static/index.html static/style.css tests/test_static_assets.py
git commit -m "feat: add microphone recording interface"
```

### Task 3: Implement the recording state machine

**Files:**
- Modify: `static/app.js`
- Test: `tests/test_static_assets.py`

- [ ] **Step 1: Write failing JavaScript contract tests**

Assert the implementation defines 20 and 30 second limits, checks `navigator.mediaDevices` and `MediaRecorder`, creates a `File`, assigns it to `state.file`, stops tracks, and auto-stops at 30 seconds.

```python
assert "RECORD_MIN_SECONDS = 20" in javascript
assert "RECORD_MAX_SECONDS = 30" in javascript
assert "state.file = new File" in javascript
assert "track.stop()" in javascript
```

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests/test_static_assets.py -q`

Expected: JavaScript recorder assertions fail.

- [ ] **Step 3: Implement recorder behavior**

Add helpers for MIME selection, timer rendering, stream cleanup, Blob URL cleanup, input mutual exclusion, start, stop, reset, and completion. Disable stop before 20 seconds and invoke stop automatically at 30 seconds.

- [ ] **Step 4: Verify GREEN**

Run: `python -m pytest tests/test_static_assets.py -q`

Expected: static and JavaScript tests pass.

- [ ] **Step 5: Commit**

```bash
git add static/app.js tests/test_static_assets.py
git commit -m "feat: connect microphone recording to cloning"
```

### Task 4: Documentation and full verification

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update documentation**

Document HTTPS microphone requirements, 20–30 second behavior, WebM/Ogg conversion, permission errors, and ffmpeg dependency.

- [ ] **Step 2: Run full automated tests**

Run: `python -m pytest -q`

Expected: all tests pass and the real deployment database remains untouched because tests use `tests/conftest.py` isolation.

- [ ] **Step 3: Run rendered browser QA**

Start Uvicorn from the worktree. Use Edge DevTools to verify desktop and 390×844 mobile layouts, DOM identity, no console errors, microphone controls, unsupported/permission error handling, and no horizontal overflow. Capture screenshots outside the repository.

- [ ] **Step 4: Verify real conversion and clone flow**

Generate a valid WebM/Ogg fixture with ffmpeg, upload it through `/api/upload`, perform TTS with the returned voice ID, then delete the test voice.

- [ ] **Step 5: Commit documentation**

```bash
git add README.md
git commit -m "docs: explain microphone recording"
```

### Task 5: Publish and deploy

**Files:**
- No new repository files beyond the completed feature.

- [ ] **Step 1: Review branch diff and secrets**

Run `git diff origin/main...HEAD --check`, inspect the file list, and scan for secrets.

- [ ] **Step 2: Push and open a draft PR**

Push `codex/microphone-recording` and open a PR to `main` with test and browser evidence.

- [ ] **Step 3: Deploy after merge**

On the server, back up the current site, pull the merged `main`, install requirements, restart `soundclon`, validate Nginx, and confirm HTTPS health.

- [ ] **Step 4: Production acceptance**

Use the HTTPS page to verify microphone permission state and perform a WebM/Ogg upload, clone, TTS, and cleanup. Confirm the API key remains only in `/etc/soundclon/soundclon.env`.
