# Project report & viva guide

## Suggested report chapters → where the evidence is
1. Introduction / problem statement / objectives – README, brief sections 1–2
2. Literature survey: AutoML, explainable AI (SHAP), RAG, Text-to-SQL, drift detection (PSI/KS), anomaly ensembles
3. System analysis & design – `docs/ARCHITECTURE.md` (diagrams, ER tables, design decisions)
4. Implementation – one subsection per module (backend) + the React frontend (state management, auto-dashboard, floating assistant) (`backend/app/...` file map in README)
5. Testing & results – run `pytest` and `scripts/evaluate_chatbot.py`; add your own tables:
   classification (Precision/Recall/F1/ROC-AUC), regression (MAE/RMSE/R²), forecasting backtest (MAE/RMSE/MAPE vs naive), anomaly precision from analyst feedback, RAG/Text-to-SQL accuracy, API latency
6. Security analysis – README "Security design" + `tests/test_sql_validator.py`, `tests/test_auth_security.py`
7. Conclusion, limitations (README "Honest limitations"), future work (Celery jobs, Alembic, Redis limiter, LIME, feature store, streaming)

## Likely viva questions
- *Why not accuracy for model selection?* Imbalanced classes; we rank by F1/ROC-AUC with a fold-variance penalty and show a baseline.
- *How do you stop the LLM from running harmful SQL?* Layered: validator (AST), allow-list, sandboxed DuckDB with external access off, timeout, row limit, authorisation before execution.
- *RAG vs Text-to-SQL?* RAG retrieves definitions/context; SQL computes exact numbers. The LLM only explains results.
- *How do you detect drift and what happens next?* PSI + KS per feature, importance-weighted alert, performance check on labelled data; recommends retraining a challenger; promotion needs human approval.
- *Why is correlation shown with a caveat?* Recommendations are associations, not causal claims.
- *What would you do at scale?* Background workers for training, Redis rate limit/cache, object storage, Alembic migrations, pgvector HNSW index.

## Improving the chatbot evaluation (required: 50–100 questions)
`scripts/evaluate_chatbot.py` generates 56 templated questions with pandas ground truth. Add 30–50 hand-written, paraphrased questions
("Where do we earn the most?", "Revenue split by customer type") and report accuracy for the rule-based planner and your chosen LLM separately.
