# Windows PowerShell: starts the React app on http://localhost:5173  (start run-backend.ps1 first, in another terminal)
Set-Location "$PSScriptRoot\frontend"
npm install --no-audit --no-fund
npm run dev
