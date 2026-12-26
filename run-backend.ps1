# Windows PowerShell: starts the API on http://localhost:8000  (run from the project root)
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path "$PSScriptRoot\.venv")) { python -m venv "$PSScriptRoot\.venv" }
& "$PSScriptRoot\.venv\Scripts\python.exe" -m pip install -q -r requirements.txt
& "$PSScriptRoot\.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000
