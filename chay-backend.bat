@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
rem Tim Python: uu tien lenh "py" (Python Launcher tren Windows), neu khong co thi dung "python"
set PY=python
where py >nul 2>nul && set PY=py -3
if not exist .venv (
  echo Dang tao moi truong ao Python...
  %PY% -m venv .venv || ( echo Khong tim thay Python. Hay cai Python 3.10+ tu python.org & pause & exit /b 1 )
)
call .venv\Scripts\activate
echo Dang cai/cap nhat thu vien (lan dau mat vai phut)...
python -m pip install -q --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
pause
