@echo off
echo ============================================
echo   JobAutopilot — First-Time Setup
echo ============================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.11+ from https://python.org
    pause
    exit /b 1
)

echo [1/4] Creating virtual environment...
python -m venv venv
call venv\Scripts\activate

echo [2/4] Installing Python dependencies...
pip install -r requirements.txt --quiet

echo [3/4] Installing Playwright browsers...
python -m playwright install chromium

echo [4/4] Setting up environment file...
if not exist .env (
    copy .env.example .env
    echo.
    echo IMPORTANT: Edit .env and add your FREE Groq API key
    echo   Get it at: https://console.groq.com (no credit card needed!)
    echo.
)

echo.
echo ============================================
echo   Setup complete!
echo ============================================
echo.
echo NEXT STEPS:
echo   1. Get free Groq API key at https://console.groq.com
echo      Edit .env and set GROQ_API_KEY=your_key
echo.
echo   2. (Optional) Set up Gmail integration:
echo      See README.md -> Gmail Setup section
echo.
echo   3. Run the app:
echo      start.bat
echo.
pause
