// ===== 声音复刻平台 — 三栏布局 JS =====
const $ = (id) => document.getElementById(id);
let state = { file: null, voiceId: null, format: "wav", inputSource: "upload" };
let objectUrls = [];
const RECORD_MIN_SECONDS = 20;
const RECORD_MAX_SECONDS = 30;
let mediaRecorder = null;
let recordStream = null;
let recordChunks = [];
let recordTimer = null;
let recordStartedAt = 0;
let recordElapsed = 0;
let recordUrl = null;
let recordRequestId = 0;
let recordPending = false;

// ---------- 工具 ----------
function toast(msg, type = "") {
  const t = $("toast");
  const icon = type === "err" ? '<svg class="ic"><use href="#i-alert"/></svg>'
              : type === "ok"  ? '<svg class="ic"><use href="#i-check"/></svg>'
              : "";
  t.innerHTML = icon + '<span>' + escapeHtml(msg) + '</span>';
  t.className = 'toast ' + type + ' show';
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add('hidden'), 4200);
}
function show(id) { $(id).classList.remove('hidden'); }
function hide(id) { $(id).classList.add('hidden'); }
function busy(btn, on) { btn.classList.toggle('loading', on); btn.disabled = on; }
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[ch]));
}
async function readJsonResponse(response) {
  try { return await response.json(); }
  catch { return { ok: false, detail: '服务返回了无法解析的响应（' + response.status + '）' }; }
}
function formatSize(bytes) {
  if (!bytes) return '未知大小';
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB';
  return (bytes / 1024 / 1024).toFixed(1) + ' MB';
}
function formatDate(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000);
  const now = new Date();
  const pad = n => String(n).padStart(2, '0');
  const isToday = d.toDateString() === now.toDateString();
  const time = pad(d.getHours()) + ':' + pad(d.getMinutes());
  if (isToday) return '今天 ' + time;
  const yesterday = new Date(now); yesterday.setDate(now.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) return '昨天 ' + time;
  return (d.getMonth()+1) + '/' + d.getDate() + ' ' + time;
}
function formatTime(ts) {
  const d = new Date(ts * 1000);
  const pad = n => String(n).padStart(2, '0');
  return d.getFullYear() + '/' + pad(d.getMonth()+1) + '/' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
}

// ---------- 页面导航 ----------
const navItems = document.querySelectorAll('.nav-item');
const pages = document.querySelectorAll('.page');
function navigateTo(pageName) {
  if (pageName !== 'upload') {
    recordRequestId += 1;
    if (recordStream || mediaRecorder) resetRecording();
  }
  navItems.forEach(n => n.classList.toggle('active', n.dataset.page === pageName));
  pages.forEach(p => {
    const match = p.id === 'page-' + pageName;
    p.classList.toggle('hidden', !match);
    if (match) {
      p.style.animation = 'none';
      p.offsetHeight; // reflow
      p.style.animation = '';
    }
  });
  if (pageName === 'tts') loadVoiceOptions();
  if (pageName === 'voices') loadVoices();
}
navItems.forEach(n => n.addEventListener('click', () => navigateTo(n.dataset.page)));

// ---------- 操作历史（API 持久化） ----------
async function loadHistory() {
  try {
    const data = await apiFetch('/api/history?limit=50');
    renderHistory(data.items || []);
  } catch {
    renderHistory([]);
  }
}
async function addHistory(type, action, detail) {
  try {
    await fetch('/api/history', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type, action, detail }),
    });
  } catch {}
  // 刷新列表以显示新记录
  loadHistory();
}
function renderHistory(items) {
  const el = $("history-list");
  if (!items || !items.length) {
    el.innerHTML = '<div class="empty-state"><svg class="ic"><use href="#i-empty"/></svg><p>暂无记录</p></div>';
    return;
  }
  el.innerHTML = items.map(h => {
    const safeType = ['clone', 'tts', 'error'].includes(h.type) ? h.type : 'info';
    return '<div class="history-item type-' + safeType + '">'
      + '<div class="history-action">' + escapeHtml(h.action) + '</div>'
      + '<div class="history-meta">' + escapeHtml(h.detail || '') + '<br>' + formatTime(h.created_at) + '</div>'
      + '</div>';
  }).join('');
}

// ---------- 音色数据 ----------
async function apiFetch(path, opts = {}) {
  const r = await fetch(path, opts);
  const data = await readJsonResponse(r);
  if (!r.ok || !data.ok) throw new Error(data.error || data.detail || '请求失败（' + r.status + '）');
  return data;
}
async function loadVoices() {
  try {
    const data = await apiFetch('/api/voices');
    const list = data.voices || [];
    $("voice-count").textContent = list.length + ' 个音色';
    const el = $("voice-list");
    if (!list.length) {
      el.innerHTML = '<div class="empty-state"><svg class="ic"><use href="#i-empty"/></svg><p>暂无音色，在上传页面开始吧</p></div>';
      return;
    }
    el.innerHTML = list.map(v => (
      '<div class="voice-item" data-voice-id="' + escapeHtml(v.voice_id) + '">'
      + '<button class="voice-main" type="button" data-action="use">'
      + '<span class="voice-name">' + escapeHtml(v.original_name || v.voice_id) + '</span>'
      + '<span class="voice-meta">' + escapeHtml(v.voice_id) + ' · ' + v.ext + ' · ' + formatSize(v.bytes) + '</span>'
      + '</button>'
      + '<button class="icon-btn" type="button" data-action="delete" title="删除音色" aria-label="删除音色"><svg class="ic"><use href="#i-trash"/></svg></button>'
      + '</div>'
    )).join('');
  } catch (e) {
    $("voice-count").textContent = '加载失败';
  }
}
async function loadVoiceOptions() {
  try {
    const data = await apiFetch('/api/voices');
    const sel = $("voice-select");
    const cur = sel.value;
    sel.innerHTML = '<option value="">-- 请选择音色 --</option>'
      + (data.voices || []).map(v =>
        '<option value="' + escapeHtml(v.voice_id) + '">' + escapeHtml(v.original_name || v.voice_id) + ' (' + v.voice_id + ')</option>'
      ).join('');
    if (cur) sel.value = cur;
  } catch {}
}
function setActiveVoice(id) {
  state.voiceId = id;
  navigateTo('tts');
  const sel = $("voice-select");
  if (sel) sel.value = id;
}

// ---------- 音色列表事件 ----------
$("voice-list").addEventListener('click', async (e) => {
  const item = e.target.closest('.voice-item');
  const action = e.target.closest('[data-action]')?.dataset.action;
  if (!item || !action) return;
  const voiceId = item.dataset.voiceId;
  if (action === 'use') { setActiveVoice(voiceId); return; }
  const btn = e.target.closest('button');
  busy(btn, true);
  try {
    await apiFetch('/api/voices/' + encodeURIComponent(voiceId), { method: 'DELETE' });
    item.remove();
    if (!$("voice-list").children.length) loadVoices();
    if (state.voiceId === voiceId) { state.voiceId = null; $("voice-select").value = ""; }
    toast('音色已删除', 'ok');
  } catch (err) {
    toast(err.message, 'err');
  } finally { busy(btn, false); }
});
$("btn-refresh").addEventListener('click', async () => {
  busy($("btn-refresh"), true);
  await loadVoices();
  busy($("btn-refresh"), false);
});

// ---------- 步骤1：上传 ----------
const drop = $("drop"), fileInput = $("file");
function clearPickedFile() {
  state.file = null;
  state.inputSource = 'upload';
  fileInput.value = '';
  $("file-info").innerHTML = '';
  $("drop-text").textContent = '点击选择，或将音频拖到此处';
  drop.classList.remove('has-file');
  $("btn-clone").disabled = true;
}
function setRecordState(name) {
  $("record-idle").classList.toggle('hidden', name !== 'idle');
  $("record-active").classList.toggle('hidden', name !== 'active');
  $("record-complete").classList.toggle('hidden', name !== 'complete');
}
function formatRecordTime(seconds) {
  return '00:' + String(seconds).padStart(2, '0') + ' / 00:' + RECORD_MAX_SECONDS;
}
function stopRecordStream() {
  if (!recordStream) return;
  recordStream.getTracks().forEach(track => track.stop());
  recordStream = null;
}
function clearRecordTimer() {
  if (recordTimer) clearInterval(recordTimer);
  recordTimer = null;
}
function clearRecordUrl() {
  if (recordUrl) URL.revokeObjectURL(recordUrl);
  recordUrl = null;
  $("record-audio").removeAttribute('src');
}
function resetRecording(clearFile = true) {
  recordRequestId += 1;
  recordPending = false;
  if (mediaRecorder) {
    mediaRecorder.ondataavailable = null;
    mediaRecorder.onstop = null;
    mediaRecorder.onerror = null;
    if (mediaRecorder.state === 'recording') mediaRecorder.stop();
  }
  mediaRecorder = null;
  recordChunks = [];
  recordElapsed = 0;
  clearRecordTimer();
  stopRecordStream();
  clearRecordUrl();
  $("record-timer").textContent = formatRecordTime(0);
  $("record-stop").disabled = true;
  $("record-stop").textContent = '20 秒后可结束';
  setRecordState('idle');
  if (clearFile) clearPickedFile();
}
function preferredRecordingMime() {
  const candidates = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/webm', 'audio/ogg'];
  return candidates.find(type => MediaRecorder.isTypeSupported?.(type)) || '';
}
function recordingExtension(mime) {
  if (mime.includes('ogg')) return 'ogg';
  if (mime.includes('mp4')) return 'm4a';
  return 'webm';
}
function recordErrorMessage(error) {
  if (error?.name === 'NotAllowedError' || error?.name === 'SecurityError') return '麦克风权限被拒绝，请在浏览器地址栏中允许麦克风访问。';
  if (error?.name === 'NotFoundError') return '没有检测到可用的麦克风设备。';
  if (error?.name === 'NotReadableError') return '麦克风正被其他程序占用，请关闭占用程序后重试。';
  return '无法启动麦克风录音：' + (error?.message || '未知错误');
}
function finishRecording() {
  clearRecordTimer();
  stopRecordStream();
  const actualElapsed = Math.floor((Date.now() - recordStartedAt) / 1000);
  recordElapsed = Math.min(RECORD_MAX_SECONDS, actualElapsed);
  const mime = mediaRecorder?.mimeType || recordChunks[0]?.type || 'audio/webm';
  const blob = new Blob(recordChunks, { type: mime });
  mediaRecorder = null;
  recordChunks = [];
  if (actualElapsed < RECORD_MIN_SECONDS) {
    resetRecording();
    toast('录音不足 20 秒，请重新录制', 'err');
    return;
  }
  if (!blob.size) {
    resetRecording();
    toast('没有录到有效音频，请重新录制', 'err');
    return;
  }
  const ext = recordingExtension(mime);
  state.file = new File([blob], 'microphone-recording.' + ext, { type: mime });
  state.inputSource = 'microphone';
  recordUrl = URL.createObjectURL(blob);
  $("record-audio").src = recordUrl;
  $("record-duration").textContent = '录音时长 ' + recordElapsed + ' 秒';
  $("btn-clone").disabled = false;
  setRecordState('complete');
  toast('录音完成，可以试听或开始克隆', 'ok');
}
function stopRecording(force = false) {
  if (!mediaRecorder || mediaRecorder.state !== 'recording') return;
  if (!force && recordElapsed < RECORD_MIN_SECONDS) return;
  mediaRecorder.stop();
}
function updateRecordTimer() {
  recordElapsed = Math.min(RECORD_MAX_SECONDS, Math.floor((Date.now() - recordStartedAt) / 1000));
  $("record-timer").textContent = formatRecordTime(recordElapsed);
  const canStop = recordElapsed >= RECORD_MIN_SECONDS;
  $("record-stop").disabled = !canStop;
  $("record-stop").textContent = canStop ? '结束录音' : (RECORD_MIN_SECONDS - recordElapsed) + ' 秒后可结束';
  if (recordElapsed >= RECORD_MAX_SECONDS) stopRecording(true);
}
async function startRecording() {
  if (!window.isSecureContext && !['localhost', '127.0.0.1'].includes(location.hostname)) {
    toast('麦克风只能在 HTTPS 安全页面中使用', 'err');
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    toast('当前浏览器不支持麦克风录音，请使用最新版 Chrome、Edge 或 Safari', 'err');
    return;
  }
  const btn = $("record-start");
  busy(btn, true);
  try {
    resetRecording();
    const requestId = ++recordRequestId;
    recordPending = true;
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordPending = false;
    if (document.hidden || requestId !== recordRequestId || $("page-upload").classList.contains('hidden')) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    recordStream = stream;
    const mime = preferredRecordingMime();
    mediaRecorder = mime ? new MediaRecorder(recordStream, { mimeType: mime }) : new MediaRecorder(recordStream);
    recordChunks = [];
    mediaRecorder.ondataavailable = event => { if (event.data.size) recordChunks.push(event.data); };
    mediaRecorder.onstop = finishRecording;
    mediaRecorder.onerror = () => {
      resetRecording();
      toast('录音设备发生错误，请重新录制', 'err');
    };
    recordStream.getTracks().forEach(track => track.addEventListener?.('ended', () => stopRecording(true), { once: true }));
    recordElapsed = 0;
    recordStartedAt = Date.now();
    $("record-timer").textContent = formatRecordTime(0);
    $("record-stop").disabled = true;
    $("record-stop").textContent = '20 秒后可结束';
    setRecordState('active');
    mediaRecorder.start(250);
    recordTimer = setInterval(updateRecordTimer, 250);
  } catch (error) {
    recordPending = false;
    resetRecording();
    toast(recordErrorMessage(error), 'err');
  } finally {
    busy(btn, false);
  }
}
function pickFile(f) {
  if (!f) return;
  const okType = /audio\/(mpeg|mp3|wav|x-wav|wave|mp4|m4a|x-m4a|webm|ogg)/.test(f.type) || /\.(mp3|wav|m4a|webm|ogg)$/i.test(f.name);
  if (!okType) { toast('只支持 mp3 / wav / m4a / webm / ogg 格式', 'err'); return; }
  if (f.size > 10 * 1024 * 1024) { toast('文件请控制在 10MB 以内', 'err'); return; }
  resetRecording(false);
  state.file = f;
  state.inputSource = 'upload';
  $("file-info").innerHTML = escapeHtml(f.name) + '<span class="file-size">' + formatSize(f.size) + '</span>';
  $("drop-text").textContent = '重新选择文件';
  drop.classList.add('has-file');
  $("btn-clone").disabled = false;
}
fileInput.addEventListener('change', (e) => { if (e.target.files[0]) pickFile(e.target.files[0]); });
['dragenter','dragover'].forEach(ev =>
  drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave','drop'].forEach(ev =>
  drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', (e) => { const f = e.dataTransfer.files[0]; if (f) pickFile(f); });
$("record-start").addEventListener('click', startRecording);
$("record-stop").addEventListener('click', () => stopRecording());
$("record-reset").addEventListener('click', () => resetRecording());
window.addEventListener('beforeunload', stopRecordStream);
window.addEventListener('pagehide', () => resetRecording());
document.addEventListener('visibilitychange', () => {
  if (document.hidden && (recordPending || recordStream || mediaRecorder?.state === 'recording')) resetRecording();
});

$("btn-clone").addEventListener("click", async () => {
  if (!state.file) return;
  const btn = $("btn-clone");
  busy(btn, true);
  toast('正在上传并克隆，请稍候（约 10～30 秒）…');
  try {
    const fd = new FormData();
    fd.append("file", state.file);
    fd.append("test_text", $("test-text").value || "");
    fd.append("sample_source", state.inputSource);
    const r = await fetch("/api/upload", { method: "POST", body: fd });
    const data = await readJsonResponse(r);
    if (!r.ok || !data.ok) {
      if (data.voice_id) state.voiceId = data.voice_id;
      throw new Error(data.error || data.detail || '上传失败（' + r.status + '）');
    }
    state.voiceId = data.voice_id;
    state.format = data.format || 'wav';
    setAudio($("test-audio"), data.audio_base64, data.mime);
    $("test-text-show").textContent = '"' + data.test_text + '"';
    navigateTo('test');
    toast('克隆完成，请试听', 'ok');
    addHistory('clone', '克隆音色', data.voice_id + ' — ' + (state.file?.name || ''));
  } catch (e) {
    toast(e.message, 'err');
    addHistory('error', '克隆失败', e.message);
  } finally { busy(btn, false); }
});

// ---------- 试听确认 ----------
$("btn-yes").addEventListener("click", () => {
  if (!state.voiceId) { toast('缺少音色 ID，请重试', 'err'); return; }
  setActiveVoice(state.voiceId);
});
$("btn-no").addEventListener("click", () => {
  resetRecording();
  navigateTo('upload');
  toast('可以换一段更干净的样本再试');
});

// ---------- TTS ----------
function b64ToBlob(b64, mime) {
  const bin = atob(b64);
  const len = bin.length;
  const bytes = new Uint8Array(len);
  for (let i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}
function setAudio(el, b64, mime) {
  const url = URL.createObjectURL(b64ToBlob(b64, mime));
  objectUrls.push(url);
  if (objectUrls.length > 6) URL.revokeObjectURL(objectUrls.shift());
  el.src = url;
  return url;
}
$("tts-text").addEventListener("input", (e) => {
  $("tts-count").textContent = e.target.value.length;
});
$("btn-tts").addEventListener("click", async () => {
  const text = $("tts-text").value.trim();
  const voiceId = $("voice-select").value;
  if (!voiceId) { toast('请先选择音色', 'err'); return; }
  if (!text) { toast('请输入要合成的文本', 'err'); return; }
  if (text.length > 5000) { toast('文本请控制在 5000 字以内', 'err'); return; }
  const btn = $("btn-tts");
  busy(btn, true);
  toast('正在生成语音…');
  state.voiceId = voiceId;
  try {
    const fd = new FormData();
    fd.append("voice_id", voiceId);
    fd.append("text", text);
    const r = await fetch("/api/tts", { method: "POST", body: fd });
    const data = await readJsonResponse(r);
    if (!r.ok || !data.ok) throw new Error(data.error || data.detail || '生成失败（' + r.status + '）');
    setAudio($("tts-audio"), data.audio_base64, data.mime);
    $("tts-download").href = $("tts-audio").src;
    $("tts-download").download = 'voice.' + (data.format || 'wav');
    show("tts-result");
    toast('生成成功', 'ok');
    addHistory('tts', '合成语音', text.slice(0, 40) + (text.length > 40 ? '…' : ''));
  } catch (e) {
    toast(e.message, 'err');
    addHistory('error', '合成失败', e.message);
  } finally { busy(btn, false); }
});

// ---------- 启动 ----------
loadHistory();
fetch('/api/health').then(r => r.json()).then(d => {
  if (!d.configured) toast('后端尚未配置有效 API Key，请在 .env 填入 MIMO_API_KEY', 'err');
}).catch(() => {});
