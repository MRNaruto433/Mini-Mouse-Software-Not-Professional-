Mouse Studio Pro
================

Files:
- mouse_studio_pro.py  : Main application (Python).
- device_templates/    : Example device template JSON files.
- requirements.txt     : Python dependencies.

Quick start:
1. Create virtual env and activate (Windows):
   python -m venv venv
   venv\Scripts\activate

2. Install deps:
   pip install -r requirements.txt

3. Run:
   python mouse_studio_pro.py

Notes:
- The app UI is ready. Actual DPI/RGB control requires device-specific packets or SDK.
- Use device_templates/ to add JSON templates for your mouse model (VID/PID and packet hex).