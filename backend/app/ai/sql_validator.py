"""SQL safety layer for LLM-generated queries (defence in depth).

Rules: exactly one statement, SELECT-only, allow-listed tables, no table functions / file access,
no dangerous functions, row limit injected into the AST. The executor adds read-only in-memory
DuckDB with external access disabled and a statement timeout on top of this.
"""
import sqlglot
from sqlglot import exp

from app.core.config import settings


class SQLValidationError(ValueError):
    pass


def _cls(*names):
    return tuple(getattr(exp, n) for n in names if hasattr(exp, n))


FORBIDDEN_NODES = _cls("Insert", "Update", "Delete", "Drop", "Create", "Alter", "Command", "Copy", "Set", "Use",
                       "Pragma", "Attach", "Detach", "Merge", "Transaction", "Commit", "Rollback", "TruncateTable",
                       "Grant", "Install", "LoadData", "Export", "Analyze")
FORBIDDEN_FUNC_PREFIXES = ("read_", "write_", "glob", "pg_", "duckdb_", "current_setting", "set_config", "getenv",
                           "load", "install", "sniff", "copy", "query", "scan", "parquet_", "csv_", "json_scan",
                           "sqlite_", "postgres_", "mysql_", "httpfs", "pragma", "lo_", "dblink", "system", "exec")
SET_OPS = _cls("Union", "Intersect", "Except")


def _parse(sql: str, dialect: str = "duckdb"):
    if not sql or not sql.strip():
        raise SQLValidationError("Empty query")
    if len(sql) > 5000:
        raise SQLValidationError("Query too long")
    try:
        stmts = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise SQLValidationError(f"Could not parse SQL: {str(exc)[:200]}")
    if len(stmts) != 1:
        raise SQLValidationError("Exactly one SQL statement is allowed")
    return stmts[0]


def validate_select_only(sql: str, dialect: str = "duckdb") -> str:
    """Generic read-only check (used for user supplied DB-import queries). Returns the normalised SQL."""
    root = _parse(sql, dialect)
    _check_root(root)
    return root.sql(dialect=dialect)


def _check_root(root) -> None:
    if not isinstance(root, (exp.Select,) + SET_OPS + _cls("Subquery")):
        raise SQLValidationError("Only SELECT statements are allowed")
    if root.find(*FORBIDDEN_NODES):
        raise SQLValidationError("Statement contains forbidden operations")
    if isinstance(root, exp.Select) and root.args.get("into"):
        raise SQLValidationError("SELECT ... INTO is not allowed")
    for f in root.find_all(exp.Func):
        name = (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()
        if name.startswith(FORBIDDEN_FUNC_PREFIXES):
            raise SQLValidationError(f"Function '{name}' is not allowed")


def validate_and_prepare(sql: str, allowed_tables: set[str], row_limit: int | None = None) -> str:
    """Validate LLM-generated SQL against the dataset allow-list and enforce a row limit."""
    row_limit = row_limit or settings.SQL_ROW_LIMIT
    root = _parse(sql)
    _check_root(root)
    cte_names = {c.alias_or_name.lower() for c in root.find_all(exp.CTE)}
    allowed = {t.lower() for t in allowed_tables}
    for t in root.find_all(exp.Table):
        if not isinstance(t.this, exp.Identifier):
            raise SQLValidationError("Table functions and file access are not allowed")
        if t.args.get("db") or t.args.get("catalog"):
            raise SQLValidationError("Schema-qualified tables are not allowed")
        name = t.name.lower()
        if name not in allowed and name not in cte_names:
            raise SQLValidationError(f"Table '{t.name}' is not available. Use: {', '.join(sorted(allowed_tables))}")
    if isinstance(root, exp.Select):
        lim = root.args.get("limit")
        current = None
        if lim is not None:
            try:
                current = int(lim.expression.name)
            except (ValueError, AttributeError):
                current = None
        if current is None or current > row_limit:
            root = root.limit(row_limit)
        return root.sql(dialect="duckdb")
    return f"SELECT * FROM ({root.sql(dialect='duckdb')}) AS q LIMIT {row_limit}"
