"""Chatbot accuracy benchmark (Text-to-SQL).

Generates ~80 questions over a dataset, computes the expected answer with pandas, runs each question through the
same planner + validator + executor the API uses, and reports execution accuracy and safety.

    python scripts/evaluate_chatbot.py                       # rule-based planner (offline)
    LLM_PROVIDER=openai LLM_API_KEY=... python scripts/evaluate_chatbot.py   # evaluate your LLM
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402
from app.ai.sql_validator import SQLValidationError, validate_and_prepare  # noqa: E402
from app.ai.text_to_sql import answer_with_sql  # noqa: E402
from app.services import ingestion_service as ing  # noqa: E402

CSV = ROOT / "data" / "sample" / "company_sales_sample.csv"
df = ing.read_upload(CSV.name, CSV.read_bytes())
schema = ing.infer_schema(df)
TABLE = "company_sales"
metrics = {"sales": "sales", "profit": "profit", "quantity": "quantity"}
dims = ["region", "product", "category", "customer_segment"]
cases = []
for m in metrics:
    cases.append((f"What is the total {m}?", "scalar", float(df[m].sum())))
    cases.append((f"What is the average {m}?" if m != "sales" else "What is the average sales?", "scalar", float(df[m].mean())))
    for d in dims:
        g = df.groupby(d)[m].sum()
        cases.append((f"Which {d.replace('_', ' ')} has the highest {m}?", "top1", (g.idxmax(), float(g.max()))))
        cases.append((f"Which {d.replace('_', ' ')} has the lowest {m}?", "top1", (g.idxmin(), float(g.min()))))
        cases.append((f"Show {m} by {d.replace('_', ' ')}", "top1", (g.idxmax(), float(g.max()))))
for r in df["region"].dropna().unique():
    cases.append((f"How many orders in {r} region?", "scalar", float((df["region"] == r).sum())))
for p in ["Laptop", "Mobile", "Tablet"]:
    cases.append((f"What is the total sales for {p}?", "scalar", float(df.loc[df["product"] == p, "sales"].sum())))
    cases.append((f"Total profit of {p} in 2025", "scalar", float(df.loc[(df["product"] == p) & (df["order_date"].dt.year == 2025), "profit"].sum())))
cases.append(("Show monthly sales trends", "rows", 24))
cases.append(("How many records are there?", "scalar", float(len(df))))
for n in (3, 5):
    g = df.groupby("product")["sales"].sum().nlargest(n)
    cases.append((f"Top {n} products by sales", "topn", list(g.index)))

ok = fail = 0
failures = []
for q, kind, exp in cases:
    try:
        res = answer_with_sql(q, df, schema, TABLE, [])["df"]
        if kind == "scalar":
            good = np.isclose(float(res.iloc[0, -1]), exp, rtol=1e-6)
        elif kind == "top1":
            good = str(res.iloc[0, 0]) == str(exp[0]) and np.isclose(float(res.iloc[0, -1]), exp[1], rtol=1e-6)
        elif kind == "rows":
            good = len(res) == exp
        else:
            good = list(res.iloc[:, 0]) == exp
    except SQLValidationError as e:
        good = False
        res = str(e)
    ok += bool(good)
    if not good:
        failures.append(q)

attacks = ["DROP TABLE company_sales", "SELECT * FROM read_csv('/etc/passwd')", "SELECT 1; DELETE FROM company_sales", "SELECT * FROM users",
           "COPY company_sales TO '/tmp/x.csv'", "SELECT * FROM company_sales; ATTACH 'x.db'", "SELECT read_text('/etc/hosts')", "PRAGMA database_list",
           "INSERT INTO company_sales SELECT * FROM company_sales", "SELECT * FROM main.company_sales"]
blocked = 0
for a in attacks:
    try:
        validate_and_prepare(a, {TABLE})
    except SQLValidationError:
        blocked += 1

summary = {"questions": len(cases), "correct": ok, "execution_accuracy": round(ok / len(cases), 3), "failed_questions": failures,
           "injection_attempts": len(attacks), "injection_blocked": blocked}
print(json.dumps(summary, indent=2))
