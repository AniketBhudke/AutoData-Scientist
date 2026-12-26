"""Natural-language -> SQL: LLM generation with self-correction, plus a deterministic rule-based planner for offline mode."""
import re
import threading

import duckdb
import pandas as pd

from app.ai import prompt_templates as P
from app.ai.llm_service import parse_json, safe_complete
from app.ai.rag_pipeline import sanitize_chunk
from app.ai.sql_validator import SQLValidationError, validate_and_prepare
from app.core.config import settings

SYN = {"revenue": ["revenue", "sales", "amount", "turnover"], "sales": ["sales", "revenue", "amount"], "income": ["income", "revenue", "sales"],
       "profit": ["profit", "margin"], "quantity": ["quantity", "qty", "units"], "units": ["quantity", "qty", "units"],
       "price": ["price"], "discount": ["discount"], "cost": ["cost"], "spend": ["spend", "amount", "sales"], "charges": ["charges", "charge"]}
AVG_HINT = re.compile(r"(price|rate|discount|age|tenure|score|margin_pct)")
STOP = {"the", "of", "by", "per", "in", "for", "and", "a", "an", "is", "are", "what", "which", "show", "me", "total", "all", "each",
        "highest", "lowest", "top", "best", "worst", "most", "least", "average", "mean", "number", "how", "many", "much", "with", "has", "have", "generated", "generate"}


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _stem(w: str) -> str:
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def _tokens(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    return set(toks) | {_stem(t) for t in toks}


def _col_score(col: str, toks: set[str]) -> float:
    parts = [p for p in col.lower().split("_") if p]
    sc = sum(2.0 for p in parts if p in toks or _stem(p) in toks)
    for w, alts in SYN.items():
        if w in toks and any(a in parts for a in alts):
            sc += 1.5
    return sc / max(len(parts), 1) ** 0.3


# ------------------------------------------------------------------ schema prompt
def schema_text(df: pd.DataFrame, schema: list[dict]) -> str:
    lines = []
    for c in schema:
        extra = ""
        if c["semantic_type"] in ("categorical", "boolean") and c["unique"] <= 30:
            extra = " values: " + ", ".join(sanitize_chunk(str(v), 40) for v in df[c["name"]].dropna().unique()[:12])
        elif c["semantic_type"] == "numeric":
            extra = f" range: {c.get('min'):.4g} .. {c.get('max'):.4g}" if c.get("min") is not None else ""
        elif c["semantic_type"] == "datetime":
            extra = f" range: {c.get('min')} .. {c.get('max')}"
        lines.append(f"- {c['name']} ({c['dtype']}, {c['semantic_type']}){extra}")
    return "\n".join(lines)


# ------------------------------------------------------------------ rule-based planner
def heuristic_sql(question: str, df: pd.DataFrame, schema: list[dict], table: str) -> dict | None:
    ql = question.lower()
    toks = _tokens(ql)
    nums = [c["name"] for c in schema if c["semantic_type"] == "numeric"]
    cats = [c["name"] for c in schema if c["semantic_type"] in ("categorical", "boolean") and 2 <= c["unique"] <= 5000]
    dcol = next((c["name"] for c in schema if c["semantic_type"] == "datetime"), None)

    metric_expr, metric_name = None, None
    scored = sorted(((_col_score(c, toks), c) for c in nums), reverse=True)
    if scored and scored[0][0] >= 1.5:
        metric_name = scored[0][1]
        metric_expr = q(metric_name)
    elif toks & {"revenue", "sales", "turnover", "income"} and {"quantity", "unit_price"} <= set(df.columns):
        metric_expr, metric_name = f"{q('quantity')} * {q('unit_price')}", "revenue"
    count_q = bool(re.search(r"\b(how many|count|number of)\b", ql))
    is_avg = bool(re.search(r"\b(average|mean|avg)\b", ql))
    if metric_expr is None and not count_q:
        return None

    # filters
    where, filt_cols = [], set()
    for c in cats:
        if df[c].nunique() > 60:
            continue
        for v in df[c].dropna().unique():
            sv = str(v)
            if len(sv) >= 3 and re.search(rf"\b{re.escape(sv.lower())}\b", ql):
                where.append(f"{q(c)} = '{sv.replace(chr(39), chr(39) * 2)}'")
                filt_cols.add(c)
                break
    ym = re.search(r"\b(20\d\d|19\d\d)\b", ql)
    if ym and dcol:
        where.append(f"EXTRACT(year FROM {q(dcol)}) = {ym.group(1)}")

    # grouping
    grain = None
    if dcol and re.search(r"\b(monthly|per month|by month|each month|month by month|trend|over time|time series)\b", ql):
        grain = "month"
    elif dcol and re.search(r"\b(yearly|annual|per year|by year|each year)\b", ql):
        grain = "year"
    elif dcol and re.search(r"\b(daily|per day|by day)\b", ql):
        grain = "day"
    elif dcol and re.search(r"\b(weekly|per week|by week)\b", ql):
        grain = "week"
    group_col = None
    if not grain:
        m = re.search(r"\b(?:by|per|each|across|which|what)\s+([a-z_ ]{2,30}?)(?:\s+(?:has|have|had|generate|generated|is|are|was|were|made|makes|sell|sold|bring|brought|contribute|contributes)\b|\s*\?|\s*$|\s+(?:in|for|with|during)\b)", ql)
        cand = sorted(((_col_score(c, _tokens(m.group(1))) if m else 0, c) for c in cats), reverse=True)
        if cand and cand[0][0] >= 1.5:
            group_col = cand[0][1]
        if not group_col:
            mentioned = sorted(((_col_score(c, toks), c) for c in cats if c not in filt_cols), reverse=True)
            if mentioned and mentioned[0][0] >= 2:
                group_col = mentioned[0][1]

    low = bool(re.search(r"\b(lowest|minimum|least|worst|bottom|smallest|fewest)\b", ql))
    high = bool(re.search(r"\b(highest|maximum|most|best|top|largest|biggest|greatest|max)\b", ql))
    topn = re.search(r"\b(?:top|bottom|best|worst)\s+(\d{1,3})\b", ql)
    if metric_expr is None:
        agg = "COUNT(*)"
        label = "record_count"
    else:
        use_avg = is_avg or (AVG_HINT.search(metric_name) is not None and not re.search(r"\b(total|sum)\b", ql) and not toks & {"revenue", "sales"})
        agg = f"AVG({metric_expr})" if use_avg else f"SUM({metric_expr})"
        label = ("average_" if use_avg else "total_") + metric_name
        if count_q and not metric_name:
            agg, label = "COUNT(*)", "record_count"
    if count_q and not re.search(r"\b(revenue|sales|profit|amount|total)\b", ql):
        agg, label = "COUNT(*)", "record_count"

    wsql = (" WHERE " + " AND ".join(where)) if where else ""
    if grain:
        expr = {"month": f"strftime(date_trunc('month', {q(dcol)}), '%Y-%m')", "year": f"CAST(EXTRACT(year FROM {q(dcol)}) AS INTEGER)",
                "day": f"strftime(date_trunc('day', {q(dcol)}), '%Y-%m-%d')", "week": f"strftime(date_trunc('week', {q(dcol)}), '%Y-%m-%d')"}[grain]
        sql = f"SELECT {expr} AS {grain}, {agg} AS {label} FROM {q(table)}{wsql} GROUP BY 1 ORDER BY 1"
        return {"sql": sql, "reasoning": f"Aggregated {label} by {grain}."}
    if group_col:
        where.append(f"{q(group_col)} IS NOT NULL")  # a NULL group is missing data, not a real segment
        wsql = " WHERE " + " AND ".join(where)
        n = int(topn.group(1)) if topn else (1 if re.search(r"\b(which|what)\b", ql) and (high or low) and not re.search(r"\b(top|bottom)\b", ql) else 10)
        order = "ASC" if low else "DESC"
        sql = f"SELECT {q(group_col)}, {agg} AS {label} FROM {q(table)}{wsql} GROUP BY 1 ORDER BY 2 {order} LIMIT {n}"
        return {"sql": sql, "reasoning": f"Grouped by {group_col}, ranked by {label}."}
    return {"sql": f"SELECT {agg} AS {label} FROM {q(table)}{wsql}", "reasoning": f"Single aggregate {label}."}


# ------------------------------------------------------------------ LLM generation
def llm_sql(question: str, df, schema, table, context_chunks: list[dict], error: str | None = None, prev_sql: str | None = None) -> dict | None:
    ctx = "\n".join(f"[{c['title']}] {sanitize_chunk(c['content'])}" for c in context_chunks)
    user = P.SQL_USER.format(table=table, schema=schema_text(df, schema), context=ctx, question=question)
    if error:
        user += f"\n\nYour previous SQL failed.\nSQL: {prev_sql}\nError: {error}\nReturn a corrected JSON."
    return parse_json(safe_complete(P.SQL_SYSTEM, user, json_mode=True))


# ------------------------------------------------------------------ execution
def run_query(df: pd.DataFrame, table: str, sql: str) -> pd.DataFrame:
    """Validate, then execute on an isolated in-memory DuckDB with external access disabled and a timeout."""
    safe_sql = validate_and_prepare(sql, {table})
    con = duckdb.connect(":memory:", config={"enable_external_access": False})
    try:
        con.register(table, df)
        con.execute("SET lock_configuration = true")
        timer = threading.Timer(settings.SQL_TIMEOUT_SECONDS, con.interrupt)
        timer.start()
        try:
            out = con.execute(safe_sql).fetchdf()
        finally:
            timer.cancel()
    except duckdb.Error as exc:
        raise SQLValidationError(f"Query failed: {str(exc)[:240]}")
    finally:
        con.close()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].astype(str)
    return out.head(settings.SQL_ROW_LIMIT)


def answer_with_sql(question, df, schema, table, context_chunks) -> dict:
    """Returns {sql, reasoning, df, mode, attempts}. Raises SQLValidationError when nothing safe could be produced."""
    attempts, last_err, prev = [], None, None
    for i in range(2):
        plan = llm_sql(question, df, schema, table, context_chunks, last_err, prev)
        mode = "llm"
        if not plan or not plan.get("sql"):
            if plan and plan.get("sql") is None and plan.get("reasoning"):
                raise SQLValidationError(plan["reasoning"])
            plan, mode = heuristic_sql(question, df, schema, table), "rules"
        if not plan:
            raise SQLValidationError("I could not map this question to the dataset's columns. Try mentioning a column name, e.g. 'total sales by region'.")
        try:
            res = run_query(df, table, plan["sql"])
            return {"sql": validate_and_prepare(plan["sql"], {table}), "reasoning": plan.get("reasoning"), "df": res, "mode": mode, "attempts": attempts}
        except SQLValidationError as exc:
            last_err, prev = str(exc), plan["sql"]
            attempts.append({"sql": plan["sql"], "error": last_err})
            if mode == "rules":
                break
    raise SQLValidationError(last_err or "Query failed")
