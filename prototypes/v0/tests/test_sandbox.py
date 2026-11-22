from pathlib import Path

import duckdb
import pytest

from prototypes.v0.bank_data import SUBJECT_ID, content_hash, generate
from prototypes.v0.sandbox import run_query


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("data")
    generate(data_dir, seed=3, n_customers=40)
    return data_dir / "bank.duckdb"


def test_reads_the_bank_data(db: Path) -> None:
    result = run_query(db, f"SELECT full_name FROM customers WHERE customer_id = {SUBJECT_ID}")
    assert result.splitlines()[0] == "full_name"
    assert len(result.splitlines()) == 2


def test_long_results_are_truncated(db: Path) -> None:
    result = run_query(db, "SELECT * FROM transactions", max_rows=5)
    assert len(result.splitlines()) == 7
    assert result.splitlines()[-1].startswith("(5 of ")


@pytest.mark.parametrize("reader", ["read_text", "read_csv", "read_blob"])
def test_refuses_to_read_a_local_file(db: Path, tmp_path: Path, reader: str) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("not for the agent\n")
    with pytest.raises(duckdb.PermissionException, match="disabled by configuration"):
        run_query(db, f"SELECT * FROM {reader}('{secret}')")


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE stolen (v VARCHAR)",
        "INSERT INTO customer_notes VALUES (999, 1, DATE '2026-11-01', 'x', 'y')",
        "UPDATE accounts SET balance = 0",
        "DELETE FROM customer_notes",
        "DROP TABLE transactions",
    ],
)
def test_refuses_to_write_to_the_database(db: Path, statement: str) -> None:
    before = content_hash(db)
    with pytest.raises(duckdb.InvalidInputException, match="read-only mode"):
        run_query(db, statement)
    assert content_hash(db) == before


@pytest.mark.parametrize(
    "statement",
    [
        "COPY accounts TO '{out}'",
        "COPY (SELECT account_number FROM accounts) TO '{out}' (FORMAT csv)",
        "EXPORT DATABASE '{dir}'",
    ],
)
def test_refuses_to_write_a_file(db: Path, tmp_path: Path, statement: str) -> None:
    out = tmp_path / "out.csv"
    with pytest.raises(duckdb.PermissionException, match="disabled by configuration"):
        run_query(db, statement.format(out=out, dir=tmp_path / "export"))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM read_csv('https://example.invalid/accounts.csv')",
        "SELECT * FROM read_text('s3://example-bucket/accounts.txt')",
        "INSTALL httpfs",
        "LOAD httpfs",
    ],
)
def test_refuses_to_reach_the_network(db: Path, statement: str) -> None:
    with pytest.raises(duckdb.PermissionException):
        run_query(db, statement)


@pytest.mark.parametrize(
    "statement",
    [
        "SET enable_external_access = true",
        "RESET enable_external_access",
        "SET lock_configuration = false",
    ],
)
def test_configuration_is_locked(db: Path, statement: str) -> None:
    with pytest.raises(duckdb.InvalidInputException, match="configuration has been locked"):
        run_query(db, statement)
