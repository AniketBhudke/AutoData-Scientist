# Start on Windows (PowerShell)

1. Install **Python 3.12** and **Node.js 20+** (https://nodejs.org, LTS).
2. Open the project folder in VS Code. Open two terminals (Terminal → New Terminal, then the `+` button).
3. Terminal 1:  `.\run-backend.ps1`   → wait for “Application startup complete”.
4. Terminal 2:  `.\run-frontend.ps1`  → open http://localhost:5173
5. Choose **User** → **Create an account** (the first account is the admin) → **Datasets** → upload `data\sample\company_sales_sample.csv`.
   Administrators should choose **Admin** and sign in to the Admin Control Center. Regular users land in their personal analytics dashboard. User accounts also have **Forgot password?**.

If PowerShell blocks scripts: `Set-ExecutionPolicy -Scope Process Bypass` and run the script again.
Manual alternative (one command per line, no `&&`):
```
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```
```
cd frontend
npm install
npm run dev
```
