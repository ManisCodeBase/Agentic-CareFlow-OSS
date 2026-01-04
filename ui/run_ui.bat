@echo off
REM CareFlow Playground UI - Windows Startup Script

echo ==========================================
echo 🏥 CareFlow Streamlit Playground
echo ==========================================
echo.

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Install dependencies
echo 📦 Checking dependencies...
python -m pip install -q streamlit>=1.40.0 requests>=2.32.0

echo.
echo ✅ Dependencies ready
echo.
echo 🚀 Starting Streamlit app...
echo    Local URL: http://localhost:8501
echo    Network URL: http//<your-ip>:8501
echo.
echo ==========================================
echo.

REM Launch Streamlit
streamlit run app_playground.py

pause
