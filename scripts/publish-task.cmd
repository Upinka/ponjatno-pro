@echo off
chcp 65001 >nul
cd /d F:\ProjectDeepSeek\dzen-portal
set PY=C:\Users\998D~1\DSH~1\DSH-RU~1\DSH-PR~1\DEPEND~1\python\python.exe

rem DSH: no publishing while a game is running. Chrome is not touched and no
rem CDP tab is opened, so the game keeps focus. Publishing resumes on the next
rem 15-minute tick after the game exits.
set "GAME_RUNNING="
for %%G in (gta_sa.exe gta5.exe fivem.exe rdr2.exe) do (
  tasklist /FI "IMAGENAME eq %%G" /NH 2>nul | find /I "%%G" >nul && set "GAME_RUNNING=1"
)
if defined GAME_RUNNING (
  echo %date% %time% game running - publish skipped >> logs\scheduler.log
  exit /b 0
)

"%PY%" scripts\ensure_chrome.py >> logs\scheduler.log 2>&1
"%PY%" scripts\dzen_publish_api.py publish >> logs\scheduler.log 2>&1
