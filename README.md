# 🫀 IntelliPulse AI
**Intelligent Predictive Analytics & AI-Based Decision Support System** — MCA Data Science final-year project.

Upload a dataset → automatic data-quality checks and EDA → AutoML (classification, regression, clustering, forecasting) →
explainable predictions → anomaly detection → a chatbot that answers questions with **validated read-only SQL + RAG** →
evidence-based recommendations → PDF/Excel/CSV reports → model registry with drift monitoring.

```
IntelliPulse-AI/
├── backend/            FastAPI service (API, ML engine, AI/RAG layer, monitoring)  ← run on :8000
│   ├── app/{api,core,models,schemas,services,ai,ml,monitoring}
│   ├── tests/          39 automated tests (auth, RBAC, SQL safety, full ML + chatbot flow)
│   ├── Dockerfile  requirements.txt  requirements-extras.txt  .env.example
├── frontend/           React 19 + Vite single-page app (12 pages + floating AI chat)  ← run on :5173
│   ├── src/{pages,components,context,api,lib,__tests__}   Recharts, React Router, Lucide
│   ├── Dockerfile (build → nginx)  nginx.conf  package.json
├── data/sample/        3 synthetic demo datasets + generator script
├── scripts/            evaluate_chatbot.py (Text-to-SQL accuracy + injection benchmark)
├── docs/               ARCHITECTURE.md, PROJECT_REPORT_GUIDE.md
└── docker-compose.yml  PostgreSQL+pgvector, backend, frontend (+ optional Ollama / MLflow)
```

## Quick start (no Docker, no API key — about 5 minutes)
Requires Python 3.12 and Node.js 20+.

```bash
# terminal 1 – backend (SQLite + built-in analyst by default)
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
cd backend && python -m uvicorn app.main:app --port 8000    # API docs: http://localhost:8000/docs

# terminal 2 – React frontend (Vite proxies /api to the backend)
cd frontend && npm install && npm run dev                   # UI: http://localhost:5173
```
Windows PowerShell: run the commands one per line (no `&&`). Open the UI → choose **User** → **Create an account** (the **first account becomes admin**) → **Datasets** →
upload `data/sample/company_sales_sample.csv` → you land on an auto-generated dashboard. Click the chat bubble (bottom-right) to talk to the AI analyst.
Administrators use the **Admin** login tab and land in the **Admin Control Center** with real platform metrics, activity trends, storage usage, API request health, alerts and account/workspace/audit controls. Regular user accounts land in the personal analytics dashboard, with quick actions and authorized datasets, experiments, models, reports and activity; local development exposes the reset token in the UI.

## The React frontend
- **Auto dashboard**: right after upload, KPI cards plus 9–15 charts chosen from your columns — trend, volume, segment trends, seasonality, breakdowns by category, share donut, outcome rates (e.g. churn by contract), distributions, strongest scatter, correlation heat-map, missing-value bars — each with a one-line insight; filter by Trends / Segments / Distributions / Relationships / Data health.
- **AI analyst everywhere**: a floating chat widget on every page plus a full-page assistant. Suggested questions are generated from your schema; every answer can show its SQL, result table, chart and the knowledge it used. “Retrain knowledge” re-profiles the dataset and rebuilds the chatbot's index.
- Drag-and-drop upload with progress stages, ML Studio with leaderboard/confusion matrix/forecast bands, explainable predictions (single, batch CSV, forecast), anomaly review, recommendations with accept/reject, reports download, model registry and drift monitor, admin console.
- Responsive layout, accessible form labels, toast notifications, role-aware UI (viewers see read-only controls).

> **About the “trained” chatbot** — it is *not* a fine-tuned language model. It is grounded on your dataset: when you upload (or press *Retrain knowledge*) the schema, per-column statistics, quality findings, insights, your data dictionary and model reports are embedded into a vector index, and numeric answers come from validated SQL. Add `LLM_PROVIDER=openai|ollama|anthropic` to let an LLM write the SQL and phrase answers; without it the built-in rule-based analyst handles the common question types.

## Docker (PostgreSQL + pgvector)
```bash
cp .env.example .env        # set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build   # UI http://localhost:8080 · API http://localhost:8000/docs
```
Optional: `--profile ollama` (local LLM; then `LLM_PROVIDER=ollama`, `LLM_MODEL=llama3.1`, `LLM_BASE_URL=http://ollama:11434/v1`) and `--profile mlflow`.

## Deploy frontend to Vercel and backend to Render
The frontend and API are separate services in this setup. Configure both sides before testing sign-in:

1. Deploy the `backend` directory as a Render web service using the included `render.yaml`. In the service's **Environment** settings, set `CORS_ORIGINS` to the exact public Vercel origin, for example `https://your-app.vercel.app` (no trailing slash). For a custom domain, include that origin too; separate multiple origins with commas.
2. Deploy the `frontend` directory as the Vercel project root. Add the environment variable `VITE_API_URL` with the Render service's public base URL, for example `https://your-backend.onrender.com` (no `/api` suffix).
3. Redeploy the Vercel project after adding or changing `VITE_API_URL`; Vite embeds it at build time. Confirm the Render service is awake and `/api/health` responds before signing in.

The login endpoints are under `/api`, so the frontend must use the Render URL and Render must allow the Vercel origin. Leaving `VITE_API_URL` unset makes the browser call the Vercel site itself, not the Render API.

## LLM / embedding providers (provider-independent)
| `LLM_PROVIDER` | What it does |
|---|---|
| `offline` (default) | No LLM. A deterministic rule-based planner turns questions into SQL and answers from templates. Everything works without a key. |
| `openai` | Any OpenAI-compatible API (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`) – OpenAI, Groq, vLLM, LM Studio… |
| `ollama` | Local models via Ollama's OpenAI-compatible endpoint. |
| `anthropic` | Anthropic Messages API. |

With an LLM enabled, SQL is generated by the model, **validated by the same safety layer**, auto-corrected once on error, and the answer is phrased by the
model from the query result only. `EMBEDDING_BACKEND` = `hashing` (default, no download) · `sentence-transformers` (`pip install -r backend/requirements-extras.txt`) · `openai`.
Vector search uses **pgvector** automatically on PostgreSQL and NumPy cosine on SQLite.

## What is implemented (mapped to the 12 modules)
| # | Module | Implementation |
|---|---|---|
| 1 | Auth & roles | Argon2id hashing, JWT with server-side session revocation (logout/disable), admin/analyst/viewer, workspace-scoped dataset access (404 on foreign ids), audit log |
| 2 | Ingestion | CSV/TSV/Excel/JSON upload, REST API import (SSRF-blocked), database import (read-only), auto column naming, type & date detection, identifier detection, schema, validation (duplicates, missing, invalid/suspicious values), size/row/column limits |
| 3 | Auto-EDA | mean/median/mode/std/skew/kurtosis/Shapiro, IQR outliers, histograms, Pearson matrix, categorical frequencies, η² grouping strength, time series, generated insights |
| 4 | Preprocessing | Reproducible cleaning → **new dataset version** with logged steps; sklearn `ColumnTransformer` pipelines (imputation, scaling, one-hot, date features) used identically at train and predict time |
| 5 | ML engine | Classification (LogReg, Tree, RF, Gradient Boosting, XGBoost, SVM), regression (Linear, Ridge, RF, GB, XGBoost), clustering (KMeans, Hierarchical, DBSCAN), forecasting (Naive, Seasonal-Naive, Holt-Winters, SARIMA, lag-GBM). Baselines, cross-validation, **stability-aware selection (never accuracy alone)**, randomized hyper-parameter tuning, leakage guard, chronological backtests |
| 6 | Anomalies | Isolation Forest, LOF, robust z-score, One-Class SVM, DBSCAN → ensemble score, severity (votes + score), per-feature explanations, **analyst feedback suppresses confirmed false positives** |
| 7 | Chatbot | Intent router → **RAG** (schema/columns/quality/insights/your data dictionary/model reports) · **Text-to-SQL** (sqlglot validation, DuckDB sandbox) · safe analytics-tool registry (no arbitrary Python) · forecasts · change-driver analysis · model explanations |
| 8 | XAI | Permutation importance, SHAP (tree models), model-agnostic baseline-occlusion explanations, partial dependence. *(LIME is not included.)* |
| 9 | Recommendations | Rules over measured evidence (quality, trend & segment declines, concentration, model drivers, anomalies, drift); each with evidence, actions and a correlation≠causation caveat; accept/reject (human-in-the-loop) |
| 10 | Reports | PDF (ReportLab + charts), multi-sheet Excel, CSV sections |
| 11 | MLOps | Experiment history, model registry with versions and stages (staging → production **only by explicit approval**), prediction logs, PSI/KS drift, performance-degradation alerts, optional MLflow logging |
| 12 | Dashboard | React app, 12 pages: Overview, Datasets, Data Quality, Exploratory Analysis, ML Studio, Predictions, Anomaly Center, AI Chatbot, Recommendations, Reports, Model Monitor, Settings |

## Security design
- **Text-to-SQL**: one statement only · `SELECT`/`WITH` only · table allow-list (the single authorised dataset) · table-functions/file access/dangerous functions rejected · row limit injected into the AST · in-memory DuckDB with `enable_external_access=false`, locked configuration and a timeout. Authorisation happens *before* retrieval or execution.
- **Prompt injection**: dataset text and retrieved chunks are sanitised and wrapped as untrusted data; the LLM never gets execution authority – its output must pass the validator regardless.
- **SSRF**: API/database imports resolve the host and refuse private/loopback/link-local addresses unless `ALLOW_LOCAL_SOURCES=true`. Credentials are never logged.
- Upload limits (size, rows, columns, extensions), JWT revocation, role checks on every write endpoint, per-IP rate limiting, audit trail, model artifacts only loaded from the storage directory.

## Testing & verification
```bash
cd backend && python -m pytest tests -q          # 40 tests, ~25 s
python scripts/evaluate_chatbot.py               # 56 ground-truth questions vs pandas + 10 injection attempts
cd frontend && npm test                          # 12 component/unit tests
# end-to-end: start the backend (fresh database), then
cd frontend && npm run test:e2e                  # renders the real React app against the live API: 17 scenarios
```
What was actually run while building this project: the backend suite passes on **SQLite and on PostgreSQL 16 with pgvector**; the React app builds, its 12 unit tests pass,
and the 17 end-to-end scenarios pass against a live backend (login, dashboard with ≥ 9 charts, all 12 pages, ML training, explainable prediction, chatbot SQL answer + forecast,
floating widget, file upload → dashboard); the chatbot benchmark scored 56/56 and blocked 10/10 injection strings.
**Not verified in the build environment**: how the UI *looks* in a real browser (tests exercise the DOM, not pixels — please eyeball it once and tell me what to adjust), the Docker images and nginx proxy (no Docker daemon),
live OpenAI/Ollama/Anthropic calls, the `sentence-transformers`/`openai` embedding backends, MLflow logging, and importing from a real remote REST API or MySQL.

## Honest limitations (good viva material)
- The benchmark questions are templated and close to what the rule-based planner expects; with an LLM, **extend `scripts/evaluate_chatbot.py` with paraphrased questions** (the spec asks for 50–100) and report both numbers.
- Training runs synchronously inside the request (fine for ≤ ~100k rows; add Celery/RQ for larger jobs). The rate limiter is in-process (use Redis behind multiple workers). Schema is created with `create_all` (add Alembic before production schema changes).
- Feature store, scheduled pipelines, real-time streams and LIME were *not* built – the project brief recommends AutoML + XAI + RAG/Text-to-SQL + drift first, which is what is here.
- Sample datasets are **synthetic** (they mimic UCI Online Retail, Telco Churn and a company-sales table, with planted anomalies/declines). For the final demo, download the real UCI / Kaggle files and upload them – no code change is needed (`InvoiceNo`, `CustomerID`… are normalised automatically; revenue is derived from `quantity × unit_price` when no revenue column exists).
- Anomaly/forecast/recommendation outputs are decision *support*: they describe associations and statistical unusualness, not causes or fraud.

## Demo script (≈10 min)
1. Sign in → upload `company_sales_sample.csv` → **Data Quality** (duplicates, missing values) → run preprocessing (new version).
2. **Exploratory Analysis** → insights, correlations, trend. 3. **ML Studio** → regression on `profit`, forecasting on `sales`; show leaderboard vs baseline → promote.
4. Upload `telco_churn_sample.csv` → classification on `churn` → **Predictions**: single record + SHAP/occlusion explanation + partial dependence.
5. **Anomaly Center** → run, confirm one, mark one false positive, re-run. 6. **AI Chatbot**: *Which region has the highest sales? · Show monthly sales trends · Why did sales decrease? · Predict next month's sales · Identify unusual transactions* → open the SQL and RAG-sources expanders.
7. **Recommendations** → generate, accept/reject. 8. **Reports** → PDF. 9. **Datasets → Versions**: upload a shifted file, then **Model Monitor → Run check** to show drift alerts.
