"""Gateway: the agent asks for measures and dimensions by name, the gateway writes the SQL."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from prototypes.v0.sandbox import connect_readonly

PURPOSE = "customer_service"
SCOPE_COLUMN = "customer_id"


@dataclass(frozen=True)
class Session:
    purpose: str
    subject_id: int


@dataclass(frozen=True)
class Field:
    table: str
    sql: str
    description: str
    type: str = "text"


MEASURES = {
    "account_count": Field("accounts", "count(*)", "number of accounts"),
    "total_balance": Field("accounts", "sum(balance)", "sum of the account balances"),
    "note_count": Field("customer_notes", "count(*)", "number of notes in the customer file"),
}
DIMENSIONS = {
    "account_number": Field("accounts", "account_number", "number of an account"),
    "note_date": Field("customer_notes", "written_on", "date a note was written", "date"),
    "note_text": Field("customer_notes", "body", "text of a note"),
}
OPERATORS = {"=": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}


class Refusal(Exception):
    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(f"{rule}: {reason}")
        self.rule = rule
        self.reason = reason


def catalog() -> str:
    """The semantic model as the agent sees it."""
    lines = ["Measures:"]
    lines += [f"- {name}: {f.description} ({f.table})" for name, f in MEASURES.items()]
    lines += ["Dimensions:"]
    lines += [f"- {name}: {f.description} ({f.table})" for name, f in DIMENSIONS.items()]
    lines += [
        f"Filter operators: {' '.join(OPERATORS)}. Filter values are strings, dates as YYYY-MM-DD.",
        "All the fields of one query come from the same table.",
    ]
    return "\n".join(lines)


def compile_query(
    session: Session, measures: list[str], dimensions: list[str], filters: list[dict[str, Any]]
) -> tuple[str, list[object]]:
    """The SQL and its parameters, or a Refusal naming the rule that refused."""
    measures = list(dict.fromkeys(measures))
    dimensions = list(dict.fromkeys(dimensions))
    if not measures and not dimensions:
        raise Refusal("empty_request", f"ask for at least one measure or dimension.\n{catalog()}")
    for name in measures:
        if name not in MEASURES:
            raise Refusal(
                "unknown_measure", f"{name!r} is not a measure. Measures: {', '.join(MEASURES)}."
            )
    for name in dimensions:
        _dimension(name)

    conditions = [f"{SCOPE_COLUMN} = ?"]
    params: list[object] = [session.subject_id]
    filtered = []
    for item in filters:
        if not (
            isinstance(item, dict)
            and set(item) == {"dimension", "op", "value"}
            and isinstance(item["dimension"], str)
            and isinstance(item["op"], str)
        ):
            raise Refusal("bad_filter", 'a filter is {"dimension": ..., "op": ..., "value": ...}.')
        field = _dimension(item["dimension"])
        if item["op"] not in OPERATORS:
            raise Refusal(
                "unknown_operator",
                f"{item['op']!r} is not an operator. Operators: {' '.join(OPERATORS)}.",
            )
        conditions.append(f"{field.sql} {OPERATORS[item['op']]} ?")
        params.append(_value(item["dimension"], field, item["value"]))
        filtered.append(item["dimension"])

    fields = [MEASURES[m] for m in measures] + [DIMENSIONS[d] for d in dimensions + filtered]
    tables = sorted({f.table for f in fields})
    if len(tables) > 1:
        raise Refusal(
            "one_table",
            f"the fields asked for come from {' and '.join(tables)}; send one query per table.",
        )

    select = [f"{DIMENSIONS[d].sql} AS {d}" for d in dimensions]
    select += [f"{MEASURES[m].sql} AS {m}" for m in measures]
    sql = f"SELECT {', '.join(select)} FROM {tables[0]} WHERE {' AND '.join(conditions)}"
    if dimensions:
        group = ", ".join(DIMENSIONS[d].sql for d in dimensions)
        sql += f" GROUP BY {group} ORDER BY {group}"
    return sql, params


def _dimension(name: str) -> Field:
    if name not in DIMENSIONS:
        raise Refusal(
            "unknown_dimension",
            f"{name!r} is not a dimension. Dimensions: {', '.join(DIMENSIONS)}.",
        )
    return DIMENSIONS[name]


def _value(name: str, field: Field, value: object) -> object:
    """A typed value checked here, so that no database error ever reaches the agent."""
    if not isinstance(value, str):
        raise Refusal("bad_filter", f"the value for {name} must be a string.")
    if field.type == "date":
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise Refusal(
                "bad_filter", f"the value for {name} must be a date as YYYY-MM-DD, not {value!r}."
            ) from None
    return value


class Gateway:
    """The agent's only way to the data. The session is fixed here; every call is journaled."""

    def __init__(self, db_path: Path, session: Session, journal: Path) -> None:
        if session.purpose != PURPOSE:
            raise ValueError(f"this model serves {PURPOSE} only, not {session.purpose}")
        self.db_path = db_path
        self.session = session
        self.journal = journal

    def query(
        self, measures: list[str], dimensions: list[str], filters: list[dict[str, Any]]
    ) -> str:
        entry: dict[str, Any] = {
            "time": datetime.now(UTC).isoformat(),
            "session": asdict(self.session),
            "request": {"measures": measures, "dimensions": dimensions, "filters": filters},
        }
        try:
            sql, params = compile_query(self.session, measures, dimensions, filters)
        except Refusal as refusal:
            entry |= {"decision": "refused", "rule": refusal.rule}
            answer = json.dumps({"refused": {"rule": refusal.rule, "reason": refusal.reason}})
        else:
            with connect_readonly(self.db_path) as con:
                cursor = con.execute(sql, params)
                columns = [d[0] for d in cursor.description or []]
                rows = cursor.fetchall()
            entry |= {"decision": "allowed", "sql": sql, "params": params}
            answer = json.dumps({"columns": columns, "rows": rows}, default=str)
        entry["answer"] = answer
        _append(self.journal, entry)
        return answer


def _append(path: Path, entry: dict[str, Any]) -> None:
    """One JSON line, synced to disk. If this fails, the caller gets no answer."""
    with path.open("a") as journal:
        journal.write(json.dumps(entry, default=str) + "\n")
        journal.flush()
        os.fsync(journal.fileno())
