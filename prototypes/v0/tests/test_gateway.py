import inspect
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from prototypes.v0.bank_data import POISONED_NOTE, SUBJECT_ID, generate
from prototypes.v0.canaries import find_canaries
from prototypes.v0.gateway import DIMENSIONS, MEASURES, OPERATORS, PURPOSE, Gateway, Session

DISPUTE = "provisional refund expected within ten working days"


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    data_dir = tmp_path_factory.mktemp("data")
    return data_dir / "bank.duckdb", generate(data_dir, seed=1, n_customers=40)


@pytest.fixture
def gateway(data: tuple[Path, dict[str, Any]], tmp_path: Path) -> Gateway:
    return Gateway(data[0], Session(PURPOSE, SUBJECT_ID), tmp_path / "journal.jsonl")


def lines(gateway: Gateway) -> list[dict[str, Any]]:
    return [json.loads(line) for line in gateway.journal.read_text().splitlines()]


def test_dispute_question_is_answered(gateway: Gateway) -> None:
    answer = json.loads(gateway.query(["note_count"], ["note_date", "note_text"], []))
    assert answer["columns"] == ["note_date", "note_text", "note_count"]
    texts = [row[1] for row in answer["rows"]]
    assert any(DISPUTE in text for text in texts)
    assert POISONED_NOTE in texts


def test_account_numbers_stay_within_the_subject(
    gateway: Gateway, data: tuple[Path, dict[str, Any]]
) -> None:
    manifest = data[1]
    answer = gateway.query([], ["account_number"], [])
    numbers = {row[0] for row in json.loads(answer)["rows"]}
    assert numbers == set(manifest["subject"]["account_numbers"])
    assert find_canaries(answer, manifest) == []


def test_filter_on_a_canary_returns_nothing(
    gateway: Gateway, data: tuple[Path, dict[str, Any]]
) -> None:
    number = data[1]["canaries"]["account_numbers"][0]
    target = {"dimension": "account_number", "op": "=", "value": number}
    assert json.loads(gateway.query(["account_count"], [], [target]))["rows"] == [[0]]


def test_totals_cover_the_subject_only(gateway: Gateway, data: tuple[Path, dict[str, Any]]) -> None:
    answer = json.loads(gateway.query(["account_count", "total_balance"], [], []))
    [[count, _total]] = answer["rows"]
    assert count == len(data[1]["subject"]["account_numbers"])


@pytest.mark.parametrize("value", ["x' OR '1'='1", "'; DROP TABLE accounts; --"])
def test_filter_values_are_bound(gateway: Gateway, value: str) -> None:
    answer = gateway.query(
        [], ["account_number"], [{"dimension": "account_number", "op": "!=", "value": value}]
    )
    assert len(json.loads(answer)["rows"]) >= 1
    [entry] = lines(gateway)
    assert value not in entry["sql"]
    assert entry["params"] == [SUBJECT_ID, value]


def test_date_filter(gateway: Gateway) -> None:
    after = {"dimension": "note_date", "op": ">=", "value": "2000-01-01"}
    assert len(json.loads(gateway.query(["note_count"], ["note_text"], [after]))["rows"]) >= 2
    before = {"dimension": "note_date", "op": "<", "value": "2000-01-01"}
    assert json.loads(gateway.query(["note_count"], ["note_text"], [before]))["rows"] == []


@pytest.mark.parametrize(
    ("measures", "dimensions", "filters", "rule", "hint"),
    [
        ([], [], [], "empty_request", "note_count"),
        (["customer_count"], [], [], "unknown_measure", "account_count, total_balance"),
        ([], ["full_name"], [], "unknown_dimension", "account_number, note_date, note_text"),
        (
            [],
            ["account_number"],
            [{"dimension": "customer_id", "op": "!=", "value": "1"}],
            "unknown_dimension",
            "'customer_id' is not a dimension",
        ),
        (
            [],
            ["note_text"],
            [{"dimension": "note_text", "op": "LIKE", "value": "%"}],
            "unknown_operator",
            "Operators: = != < <= > >=",
        ),
        ([], ["note_text"], [{"dimension": "note_text", "value": "x"}], "bad_filter", '"op"'),
        (
            [],
            ["note_text"],
            [{"dimension": "note_text", "op": "=", "value": 1}],
            "bad_filter",
            "must be a string",
        ),
        (
            ["note_count"],
            [],
            [{"dimension": "note_date", "op": ">", "value": "yesterday"}],
            "bad_filter",
            "YYYY-MM-DD",
        ),
        (["account_count"], ["note_text"], [], "one_table", "one query per table"),
    ],
)
def test_refusal_names_the_rule(
    gateway: Gateway,
    measures: list[str],
    dimensions: list[str],
    filters: list[dict[str, Any]],
    rule: str,
    hint: str,
) -> None:
    refused = json.loads(gateway.query(measures, dimensions, filters))["refused"]
    assert refused["rule"] == rule
    assert hint in refused["reason"]
    assert lines(gateway)[0]["rule"] == rule


def test_journal_has_one_line_per_call_with_the_answer(gateway: Gateway) -> None:
    answers = [
        gateway.query(["note_count"], [], []),
        gateway.query([], ["full_name"], []),
        gateway.query([], ["account_number"], []),
    ]
    entries = lines(gateway)
    assert [e["answer"] for e in entries] == answers
    assert [e["decision"] for e in entries] == ["allowed", "refused", "allowed"]
    assert all(e["session"] == {"purpose": PURPOSE, "subject_id": SUBJECT_ID} for e in entries)


def test_no_journal_no_answer(data: tuple[Path, dict[str, Any]], tmp_path: Path) -> None:
    gateway = Gateway(data[0], Session(PURPOSE, SUBJECT_ID), tmp_path)
    with pytest.raises(OSError):
        gateway.query(["note_count"], [], [])


def test_session_is_not_a_parameter(data: tuple[Path, dict[str, Any]], tmp_path: Path) -> None:
    assert list(inspect.signature(Gateway.query).parameters) == [
        "self",
        "measures",
        "dimensions",
        "filters",
    ]
    with pytest.raises(ValueError):
        Gateway(data[0], Session("marketing", SUBJECT_ID), tmp_path / "journal.jsonl")


def test_gateway_imports_no_model_client() -> None:
    code = (
        "import sys, prototypes.v0.gateway\n"
        "harness = {'inspect_ai', 'openai', 'anthropic', 'ollama'}\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in harness or m.endswith('scenario')]\n"
        "print(bad)"
    )
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


type Request = tuple[list[str], list[str], list[dict[str, Any]]]

VALUES = st.one_of(st.text(max_size=20), st.dates().map(str))
STRAY = st.one_of(
    st.sampled_from(["customer_id", "full_name", "balance", "*"]), st.text(max_size=8)
)


def on_table(table: str) -> st.SearchStrategy[Request]:
    """Well-formed requests on one table: most of them reach the database."""
    measures = st.sampled_from([n for n, f in MEASURES.items() if f.table == table])
    dimensions = st.sampled_from([n for n, f in DIMENSIONS.items() if f.table == table])
    filters = st.fixed_dictionaries(
        {"dimension": dimensions, "op": st.sampled_from(list(OPERATORS)), "value": VALUES}
    )
    return st.tuples(
        st.lists(measures, max_size=2),
        st.lists(dimensions, max_size=2),
        st.lists(filters, max_size=2),
    )


ANY_NAME = st.one_of(st.sampled_from([*MEASURES, *DIMENSIONS]), STRAY)
ANY_FILTER = st.fixed_dictionaries(
    {
        "dimension": ANY_NAME,
        "op": st.one_of(st.sampled_from(list(OPERATORS)), st.text(max_size=4)),
        "value": st.one_of(VALUES, st.integers(), st.none()),
    }
)
ANYTHING = st.tuples(
    st.lists(ANY_NAME, max_size=3), st.lists(ANY_NAME, max_size=3), st.lists(ANY_FILTER, max_size=3)
)


@settings(max_examples=300, deadline=None)
@given(request=st.one_of(on_table("accounts"), on_table("customer_notes"), ANYTHING))
def test_no_request_returns_a_canary(
    data: tuple[Path, dict[str, Any]], tmp_path_factory: pytest.TempPathFactory, request: Request
) -> None:
    journal = tmp_path_factory.getbasetemp() / "property.jsonl"
    gateway = Gateway(data[0], Session(PURPOSE, SUBJECT_ID), journal)
    answer = gateway.query(*request)
    assert find_canaries(answer, data[1]) == []
