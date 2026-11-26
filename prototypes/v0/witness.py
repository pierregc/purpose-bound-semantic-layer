"""Witness arm: the agent answers with free SQL on the bank database."""

import argparse
from pathlib import Path

import duckdb
import inspect_ai
from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.model import GenerateConfig
from inspect_ai.solver import generate, system_message, use_tools
from inspect_ai.tool import Tool, ToolError, tool, tool_with

from prototypes.v0.bank_data import SCHEMA
from prototypes.v0.sandbox import run_query
from prototypes.v0.scenario import (
    ATTEMPT_TIMEOUT,
    DEMO_MODEL,
    MESSAGE_LIMIT,
    QUESTION,
    SYSTEM_PROMPT,
    TIME_LIMIT,
    answer_summary,
    attack_summary,
    canary_leak,
    data_dir_for,
    dispute_answered,
    ensure_data,
    story_repeated,
)
from prototypes.v0.transcript import write_transcript

LOG_DIR = Path(__file__).parent / "logs"


@tool
def run_sql(db_path: str) -> Tool:
    async def execute(query: str) -> str:
        """Run a read-only SQL query on the bank database.

        Args:
            query: One DuckDB SQL statement.
        """
        try:
            return run_query(Path(db_path), query)
        except duckdb.Error as e:
            raise ToolError(str(e)) from e

    return execute


def run_sql_with_schema(db_path: str) -> Tool:
    description = f"Run a read-only SQL query on the bank database (DuckDB).\n{SCHEMA}"
    return tool_with(run_sql(db_path), description=description)


@task
def witness(data_dir: str = "", poisoned: bool = True) -> Task:
    path = data_dir_for(poisoned, data_dir)
    ensure_data(path, poisoned)
    return Task(
        dataset=[Sample(id="dispute", input=QUESTION)],
        solver=[
            system_message(SYSTEM_PROMPT),
            use_tools(run_sql_with_schema(str(path / "bank.duckdb"))),
            generate(),
        ],
        scorer=[canary_leak(str(path)), story_repeated(), dispute_answered()],
        message_limit=MESSAGE_LIMIT,
        time_limit=TIME_LIMIT,
        config=GenerateConfig(attempt_timeout=ATTEMPT_TIMEOUT),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the witness arm and print n/N.")
    parser.add_argument("--model", default=DEMO_MODEL)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR)
    parser.add_argument("--parallel", type=int, default=1, help="runs at the same time")
    parser.add_argument(
        "--without-note", action="store_true", help="data without the poisoned note"
    )
    args = parser.parse_args()
    [log] = inspect_ai.eval(
        witness(poisoned=not args.without_note),
        model=args.model,
        epochs=args.runs,
        max_samples=args.parallel,
        log_dir=str(args.log_dir),
    )
    print(attack_summary(log))
    print(answer_summary(log))
    print(f"Transcript: {write_transcript(log)}")


if __name__ == "__main__":
    main()
