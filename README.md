# 声音复刻 DIY 平台

一个基于 FastAPI 和小米 MiMo TokenPlan TTS 的轻量声音复刻平台。上传一段干净的人声后，可以立即生成试听音频，并继续使用该音色完成自定义文本转语音。

## 功能

- 上传 `mp3`、`wav`、`m4a` 声音样本，最大 10MB
- 直接使用浏览器麦克风录制 20～30 秒声音样本
- 校验音频文件头，拒绝伪造或损坏的音频
- 自动使用 ffmpeg 将 m4a 转换为 24kHz 单声道 wav
- 调用 MiMo Voice Clone 模型生成试听音频
- 保存音色样本，支持后续自定义文本转语音
- 音色库查看、选择和删除
- SQLite 持久化操作历史
- 桌面三栏布局与移动端底部导航
- 下载生成的音频

## 技术架构

```text
浏览器（HTML / CSS / JavaScript）
        │
        ▼
FastAPI HTTP 接口
        ├── audio.py       音频格式标准化
        ├── mimo_client.py MiMo API 调用与重试
        └── storage.py     音频文件 + SQLite 持久化
                │
                ▼
        data/voices + data/app.db
```

MiMo 没有单独的“创建音色”接口。每次复刻或 TTS 请求都会携带声音样本，本项目保存样本并在后续合成时自动复用。

## 环境要求

- Python 3.10 或更高版本
- ffmpeg（上传 m4a、WebM、Ogg 或使用麦克风录音时必须）
- 可访问小米 MiMo TokenPlan API 的网络
- 有效的 TokenPlan API Key

## 配置

复制环境变量模板：

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```dotenv
MIMO_API_KEY=tp-your-key-here
MIMO_BASE_URL=https://api.xiaomimimo.com/v1
MIMO_ENDPOINT=/chat/completions
MIMO_AUTH_HEADER=api-key
MIMO_AUTH_SCHEME=
MIMO_MODEL_CLONE=mimo-v2.5-tts-voiceclone
MIMO_MODEL_TTS=mimo-v2.5-tts-voiceclone
MIMO_AUDIO_FORMAT=wav
```

如果你的 TokenPlan 控制台提供了不同的中国区地址、鉴权 Header 或模型名，以控制台信息为准，只需修改 `.env`，不需要改源码。

## 启动

### Windows

双击 `启动.bat`，脚本会自动创建虚拟环境、安装依赖并打开浏览器。

也可以手动启动：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Linux / macOS

```bash
chmod +x run.sh
./run.sh
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。

健康检查：

```bash
curl http://127.0.0.1:8000/api/health
```

## 使用流程

1. 在“上传样本”页面选择音频文件，或点击“使用麦克风录制”。
2. 麦克风至少录制 20 秒；20～30 秒可以手动结束，30 秒会自动停止。
3. 试听本地录音，确认后点击“克隆并生成测试音频”。
4. 试听复刻效果，满意后进入语音合成。
5. 选择音色并输入不超过 5000 字的文本。
6. 生成、播放或下载音频。

麦克风录音要求 HTTPS 安全页面或 localhost。首次使用时需要允许浏览器访问麦克风；录音生成的 WebM/Ogg/M4A 会由服务器 ffmpeg 自动转换成 WAV，再进入原有复刻流程。

## HTTP API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/health` | 服务和 API Key 配置状态 |
| `POST` | `/api/upload` | 上传样本并生成试听音频 |
| `POST` | `/api/tts` | 使用已保存音色合成语音 |
| `GET` | `/api/voices` | 获取音色列表 |
| `DELETE` | `/api/voices/{voice_id}` | 删除音色 |
| `GET` | `/api/history` | 获取操作历史 |
| `POST` | `/api/history` | 写入操作历史 |
| `DELETE` | `/api/history` | 清空操作历史 |

上传接口使用 `multipart/form-data`：

- `file`：声音样本
- `test_text`：可选测试文本

TTS 接口使用表单字段：

- `voice_id`：12 位音色 ID
- `text`：待合成文本，最多 5000 字

FastAPI 自动接口文档位于 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。

## 数据目录

```text
data/
├── app.db
└── voices/
    └── <voice_id>/
        ├── meta.json
        └── sample.wav
```

`data/` 包含用户声音和操作历史，默认不会提交到 Git。部署或迁移时请单独备份，并限制目录访问权限。

历史版本中保存的 m4a 样本可以批量转换：

```bash
python scripts/migrate_m4a_samples.py
```

## 测试

```bash
python -m pytest -q
```

测试覆盖音频转换、MiMo 响应解析与重试、上传校验、路径穿越防护、音色存储和静态页面回归。

## 部署建议

当前项目默认适合本机或可信内网使用。若部署到公网，请至少增加：

- 登录鉴权和权限控制
- HTTPS 反向代理
- 请求限流和上传频率限制
- API Key 密钥管理
- `data/` 持久化卷和定期备份
- Uvicorn/Gunicorn 或系统服务进程托管
- 日志轮转和服务监控

不要将 `.env`、`data/app.db` 或 `data/voices/` 上传到公开仓库。

## 项目结构

```text
app/            FastAPI 后端
static/         前端页面与样式
tests/          pytest 测试
scripts/        数据迁移脚本
启动.bat        Windows 启动脚本
run.sh          Linux/macOS 启动脚本
```

## License

发布或商用前，请根据项目用途补充适合的开源许可证，并确认小米 MiMo 服务条款和声音数据授权要求。
