@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 缓存与临时目录统一放在项目目录下，避免占用 C 盘
if not exist ".tmp" mkdir ".tmp"
set "TMP=%~dp0.tmp"
set "TEMP=%~dp0.tmp"
set "PIP_CACHE_DIR=%~dp0.pip-cache"
echo ============================================================
echo  QA Automation Toolkit 环境安装
echo  说明：虚拟环境 .venv 与依赖全部安装在项目目录内，不占用 C 盘
echo ============================================================
echo.

set "PY="
if exist ".venv\Scripts\python.exe" goto :deps

echo [1/3] 正在寻找 Python 3.11 ...
py -3.11 -c "import tkinter" >nul 2>nul
if not errorlevel 1 (
  set "PY=py -3.11"
  goto :create
)
py -3 -c "import tkinter" >nul 2>nul
if not errorlevel 1 (
  set "PY=py -3"
  goto :create
)
python -c "import tkinter" >nul 2>nul
if not errorlevel 1 (
  set "PY=python"
  goto :create
)
echo [错误] 未找到带 tkinter 的 Python 3.10+。
echo 请先安装 Python 3.11（python.org，安装时勾选 tcl/tk 与 Add to PATH）后重试。
pause
exit /b 1

:create
echo [1/3] 正在创建虚拟环境 .venv ...
%PY% -m venv .venv
if errorlevel 1 (
  echo [错误] 虚拟环境创建失败。
  pause
  exit /b 1
)

:deps
echo [2/3] 正在安装 Python 依赖（优先使用腾讯云 PyPI 镜像，国内下载更快）...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip >nul 2>nul
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --timeout 60 --retries 2 -i https://mirrors.cloud.tencent.com/pypi/simple --trusted-host mirrors.cloud.tencent.com -r requirements.txt
if errorlevel 1 (
  echo 镜像源安装失败，尝试默认源再试一次 ...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo [错误] 依赖安装失败，请检查网络后重新运行 install.bat。
    pause
    exit /b 1
  )
)

echo [3/3] 正在自检运行环境 ...
".venv\Scripts\python.exe" -c "import tkinter, cv2, numpy, PIL, yaml, playwright, requests, pytest; print('依赖自检通过：tkinter / OpenCV / PyYAML / Playwright / requests / pytest')"
if errorlevel 1 (
  echo [错误] 依赖自检失败，请重新运行 install.bat。
  pause
  exit /b 1
)
echo.
echo 安装完成！现在可以双击 start_game_tool.bat 或 start_soft_tool.bat 启动工具。
echo 提示：SoftAutoTest 默认复用本机 Microsoft Edge / Google Chrome；如均未安装，
echo       可执行 ".venv\Scripts\python.exe -m playwright install chromium" 安装内置内核。
echo.
rmdir /s /q ".tmp" >nul 2>nul
pause
