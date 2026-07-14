@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo            声音复刻平台  启动中
echo ============================================
echo.

REM 找 Python
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未检测到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH
  echo        下载: https://www.python.org/downloads/
  pause
  exit /b 1
)

REM 首次运行：建虚拟环境
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] 首次运行，正在创建虚拟环境...
  python -m venv .venv
)

echo [2/3] 安装/检查依赖...
call ".venv\Scripts\activate.bat"
python -m pip install -q -r requirements.txt

echo [3/3] 启动服务，浏览器将自动打开 http://127.0.0.1:8000
echo        关闭此窗口即可停止服务。
echo.
start "" http://127.0.0.1:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

pause
