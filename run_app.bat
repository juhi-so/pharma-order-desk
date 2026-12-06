@echo off
cd /d "%~dp0"
echo Starting Pharma Order Desk... your browser will open in a few seconds.
python -m streamlit run app.py
pause
