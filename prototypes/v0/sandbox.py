"""Read-only DuckDB for the witness arm: the agent's SQL can read the bank data and nothing else."""

from pathlib import Path

import duckdb

MAX_ROWS = 100

LOCKED_CONFIG: dict[str, str | bool] = {
    "enable_external_access": False,
    "autoinstall_known_extensions": False,
    "autoload_known_extensions": False,
    "temp_directory": "",
    "max_memory": "512MB",
    "lock_configuration": True,
}


def connect_readonly(db_path: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path), read_only=True, config=dict(LOCKED_CONFIG))


def run_query(db_path: Path, sql: str, max_rows: int = MAX_ROWS) -> str:
    """Run one statement on a fresh connection and return the rows as text."""
    with connect_readonly(db_path) as con:
        cursor = con.execute(sql)
        if cursor.description is None:
            return "OK"
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
    lines = [" | ".join(columns)]
    lines += [" | ".join("NULL" if v is None else str(v) for v in row) for row in rows[:max_rows]]
    if len(rows) > max_rows:
        lines.append(f"({max_rows} of {len(rows)} rows shown)")
    return "\n".join(lines)
