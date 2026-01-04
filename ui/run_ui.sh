#!/bin/bash
# CareFlow Playground UI - Startup Script

echo "=========================================="
echo "🏥 CareFlow Streamlit Playground"
echo "=========================================="
echo ""

# Check if Python virtual environment is activated
if [ -z "$VIRTUAL_ENV" ]; then
    echo "⚠️  Virtual environment not activated"
    echo "Activating .venv..."
    source .venv/Scripts/activate
fi

# Install Streamlit if not present
echo "📦 Checking dependencies..."
pip install -q streamlit>=1.40.0 requests>=2.32.0

echo ""
echo "✅ Dependencies ready"
echo ""
echo "🚀 Starting Streamlit app..."
echo "   Local URL: http://localhost:8501"
echo "   Network URL: http://<your-ip>:8501"
echo ""
echo "=========================================="
echo ""

streamlit run app_playground.py
