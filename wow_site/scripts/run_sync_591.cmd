@echo off
rem Scheduled-task wrapper: cd to the project root and append output to logs\sync_591.log.
rem Schema changes are not handled here; run `uv run alembic upgrade head` manually.
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
if not exist logs mkdir logs
set PYTHONUTF8=1
echo [%date% %time%] start >> logs\sync_591.log
"C:\Users\49\.local\bin\uv.exe" run --extra detection-yolo --extra vlm python -u -m scripts.sync_591 all >> logs\sync_591.log 2>&1
set "code=%errorlevel%"
echo [%date% %time%] exit=%code% >> logs\sync_591.log
exit /b %code%
