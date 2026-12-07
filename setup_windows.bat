@echo off
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
crawl4ai-setup
echo.
echo Listo. Siguiente: edita .env y ejecuta  python scripts\01_test_cloud.py
