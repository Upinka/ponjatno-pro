@echo off
cd /d F:\ProjectDeepSeek\dzen-portal
set PY=C:\Users\998D~1\DSH~1\DSH-RU~1\DSH-PR~1\DEPEND~1\python\python.exe
"%PY%" scripts\ensure_chrome.py >> logs\scheduler.log 2>&1
"%PY%" scripts\dzen_publish_api.py publish --slot now >> logs\scheduler.log 2>&1
if errorlevel 1 call :fallback
goto :eof
:fallback
echo DANZEN-DOWN >> logs\scheduler.log
"%PY%" scripts\fallback_telegram.py >> logs\scheduler.log 2>&1
goto :eof
