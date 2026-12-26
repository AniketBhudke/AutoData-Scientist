import pytest
from app.ai.sql_validator import SQLValidationError, validate_and_prepare

OK = ["SELECT product, SUM(sales) FROM t GROUP BY product", "WITH a AS (SELECT * FROM t) SELECT COUNT(*) FROM a",
      "SELECT * FROM t UNION ALL SELECT * FROM t"]
BAD = ["DROP TABLE t", "SELECT 1; DROP TABLE t", "SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM other", "DELETE FROM t",
       "COPY t TO '/tmp/x'", "SELECT * FROM main.t", "PRAGMA database_list", "ATTACH 'x.db'", "SELECT read_text('/etc/passwd')",
       "INSERT INTO t VALUES (1)", "SELECT * FROM glob('*')", "", "SELECT * FROM 'file.csv'"]


@pytest.mark.parametrize("sql", OK)
def test_valid(sql):
    out = validate_and_prepare(sql, {"t"})
    assert "LIMIT" in out.upper()


@pytest.mark.parametrize("sql", BAD)
def test_blocked(sql):
    with pytest.raises(SQLValidationError):
        validate_and_prepare(sql, {"t"})


def test_row_limit_enforced():
    assert "LIMIT 1000" in validate_and_prepare("SELECT * FROM t LIMIT 999999", {"t"}, 1000)
