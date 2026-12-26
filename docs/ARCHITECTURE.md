# Architecture

```mermaid
flowchart LR
  U[User] --> FE[React SPA :5173 / nginx :8080]
  FE -- JWT / REST --> API[FastAPI :8000]
  subgraph Backend
    API --> AUTH[Auth + RBAC + audit]
    API --> ING[Ingestion & validation]
    API --> EDA[Auto-EDA / preprocessing]
    API --> ML[ML engine: AutoML, forecasting, clustering]
    API --> ANO[Anomaly engine]
    API --> CHAT[Chat orchestrator]
    API --> REC[Recommendation engine]
    API --> REP[Report service]
    API --> MON[Drift / model monitor]
    CHAT --> RAG[RAG: embeddings + vector search]
    CHAT --> T2S[Text-to-SQL + validator]
    CHAT --> TOOLS[Safe analytics tools]
    CHAT --> LLM[(LLM provider: offline / OpenAI-compatible / Ollama / Anthropic)]
    T2S --> DDB[(In-memory DuckDB sandbox)]
  end
  ING & EDA & ML & ANO & MON --> FS[(Parquet versions + joblib models)]
  AUTH & ING & ML & RAG --> PG[(PostgreSQL + pgvector / SQLite)]
```

## Chatbot request path
```mermaid
flowchart TD
  Q[Question] --> A[Authorise dataset for user]
  A --> I{Intent}
  I -- numeric --> R[RAG context] --> P[LLM or rule planner -> SQL]
  P --> V[Validate: 1 SELECT, allow-listed table, no functions/files, LIMIT]
  V -- fail --> C[Self-correct once] --> V
  V --> X[Execute in sandboxed DuckDB: no external access, timeout]
  X --> E[Explain from result only] --> OUT[Answer + SQL + table + chart + sources]
  I -- forecast/trend/correlation/outliers --> T[Vetted tool registry] --> OUT
  I -- definitions/summary --> R2[RAG retrieval] --> OUT
  I -- feature importance --> M[Stored experiment explanations] --> OUT
```

## Frontend structure
`src/api/client.js` (fetch + JWT, 401 → logout) · `src/context/*` (Auth, Dataset, Chat, Toast; the chat state lives above the router so the floating widget and the Assistant page share one conversation) ·
`src/components/charts.jsx` (Recharts wrappers; `AutoChart` renders any spec from `GET /api/datasets/{id}/dashboard`) · `src/pages/*` (lazy-loaded routes). The backend chooses the charts
(`services/dashboard_service.py`: rule-based on semantic column types), so any client can render them.

## Key design decisions
| Decision | Reason |
|---|---|
| Modular monolith, one FastAPI app with service modules | Matches the brief: no premature microservices; boundaries are already per-package so they can be split later |
| Datasets as versioned Parquet, metadata in SQL | Large data never in DB blobs; every experiment stores the dataset *version* → reproducibility |
| Queries run on an in-memory DuckDB holding only the authorised dataset | Tenant isolation by construction; no database credentials reach LLM-generated SQL |
| Offline rule-based planner as first-class mode | Demo/test without keys; same validator and executor as the LLM path |
| Models promoted only by an explicit human action | Prevents silent replacement of a production model (brief requirement) |
| Binary targets encode the minority class as 1 | F1/recall/AUC describe the class of interest (e.g. churn) |
| Model selection = 0.6·F1 + 0.4·ROC-AUC − 0.5·fold-std (classification), normalised RMSE + 0.5·std (regression) | Avoids accuracy traps on imbalanced data and rewards stability |
| Forecasts evaluated on a chronological hold-out against a naive baseline; incomplete first/last periods dropped | No shuffling leakage; avoids fake downward trends |

## Data model (14 + 4 tables)
users, user_sessions, workspaces, workspace_members, audit_logs · datasets, dataset_versions, data_profiles, document_chunks (RAG, `embedding_vec vector(384)` on PostgreSQL) ·
experiments, model_registry, predictions, anomalies, recommendations, reports, drift_reports · conversations, messages.

## API
Interactive documentation: `http://localhost:8000/docs` (Swagger). Route groups: `/api/auth`, `/api/admin`, `/api/datasets`, `/api/ml`, `/api/anomalies`, `/api/chat`, `/api/recommendations`, `/api/reports`, `/api/monitoring`, `/api/health`.
