@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  call install.bat
)
start "" ".venv\Scripts\pythonw.exe" -m game_auto_test
if errorlevel 1 (
  echo 启动失败，请改用命令行查看日志：.venv\Scripts\python.exe -m game_auto_test
  pause
)
