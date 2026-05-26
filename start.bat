@echo off
echo Starting JobAutopilot...
call venv\Scripts\activate 2>nul || (
    echo Virtual environment not found. Run setup.bat first!
    pause
    exit /b 1
)
cd backend
start "" "http://localhost:8000"
python -m uvicorn main:app --reload --port 8000 --host 0.0.0.0
