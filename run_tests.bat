@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
if not exist ".venv\Scripts\python.exe" (
  call install.bat
)
echo 正在运行 20 条单元测试（约 7 秒；另可执行 pytest -q 运行 41 条含 YAML 用例的测试）...
".venv\Scripts\python.exe" -m unittest discover -s tests -v
echo.
pause
