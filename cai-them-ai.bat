@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
if not exist .venv ( echo Hay chay chay-backend.bat truoc. & pause & exit /b 1 )
call .venv\Scripts\activate
echo Dang cai mo hinh phat hien anh AI va OCR tieng Viet (khoang 1-2GB, mat vai phut)...
python -m pip install -r requirements-ai.txt
echo Xong. Hay tat va chay lai chay-backend.bat.
pause
