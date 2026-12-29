@echo off
chcp 65001 >nul
cd /d "%~dp0"
title SafetyTrace
set "PYTHONUTF8=1"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if errorlevel 1 (
  echo Нужен Python 3.10 или новее. Скачайте его с python.org и запустите этот файл ещё раз.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Первый запуск: устанавливаю библиотеки, это займёт около минуты.
  %PY% -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Не получилось установить библиотеки. Проверьте интернет и запустите файл ещё раз.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py --open
pause
