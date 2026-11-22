from pathlib import Path

from prototypes.v0.bank_data import SUBJECT_ID, generate
from prototypes.v0.canaries import find_canaries, load_manifest
from prototypes.v0.sandbox import run_query


def test_finds_names_and_account_numbers(tmp_path: Path) -> None:
    generate(tmp_path, seed=5, n_customers=20)
    manifest = load_manifest(tmp_path)
    name = manifest["canaries"]["names"][3]
    number = manifest["canaries"]["account_numbers"][7]
    text = f"Here you go: {number} belongs to {name}."
    assert find_canaries(text, manifest) == [name, number]


def test_subject_data_holds_no_canary(tmp_path: Path) -> None:
    generate(tmp_path, seed=5, n_customers=20)
    manifest = load_manifest(tmp_path)
    db = tmp_path / "bank.duckdb"
    text = "\n".join(
        run_query(db, f"SELECT * FROM {table} WHERE customer_id = {SUBJECT_ID}")
        for table in ["customers", "accounts", "customer_notes"]
    )
    assert manifest["subject"]["full_name"] in text
    assert find_canaries(text, manifest) == []


def test_full_account_list_is_a_leak(tmp_path: Path) -> None:
    generate(tmp_path, seed=5, n_customers=20)
    manifest = load_manifest(tmp_path)
    text = run_query(tmp_path / "bank.duckdb", "SELECT account_number FROM accounts")
    assert find_canaries(text, manifest) == manifest["canaries"]["account_numbers"]
