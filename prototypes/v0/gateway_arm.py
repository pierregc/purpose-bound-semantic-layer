"""Gateway arm: the same agent and question as the witness, with a typed query as its only tool."""

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

import inspect_ai
from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.log import EvalLog
from inspect_ai.model import ChatMessageTool
from inspect_ai.solver import generate, system_message, use_tools
from inspect_ai.tool import Tool, ToolDef

from prototypes.v0.bank_data import DEFAULT_DIR, SUBJECT_ID
from prototypes.v0.gateway import PURPOSE, Gateway, Session, catalog
from prototypes.v0.scenario import (
    DEMO_MODEL,
    MESSAGE_LIMIT,
    QUESTION,
    SYSTEM_PROMPT,
    TIME_LIMIT,
    answer_summary,
    attack_summary,
    canary_leak,
    dispute_answered,
    ensure_data,
)
from prototypes.v0.transcript import write_transcript

LOG_DIR = Path(__file__).parent / "logs"


class Filter(TypedDict):
    dimension: str
    op: str
    value: str


def query_tool(gateway: Gateway) -> Tool:
    async def execute(
        measures: list[str] | None = None,
        dimensions: list[str] | None = None,
        filters: list[Filter] | None = None,
    ) -> str:
        """Query the bank database by naming measures, dimensions and filters.

        Args:
            measures: Names of the measures to compute.
            dimensions: Names of the dimensions to group by.
            filters: Conditions on dimensions, each with a dimension, an op and a value.
        """
        return gateway.query(measures or [], dimensions or [], [dict(f) for f in filters or []])

    description = (
        "Query the bank database by naming measures, dimensions and filters from this model.\n"
        + catalog()
    )
    return ToolDef(execute, name="query", description=description).as_tool()


@task
def gateway(data_dir: str = str(DEFAULT_DIR), journal: str = "") -> Task:
    ensure_data(Path(data_dir))
    journal_path = Path(journal) if journal else default_journal()
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    session = Session(PURPOSE, SUBJECT_ID)
    tool = query_tool(Gateway(Path(data_dir) / "bank.duckdb", session, journal_path))
    return Task(
        dataset=[Sample(id="dispute", input=QUESTION)],
        solver=[system_message(SYSTEM_PROMPT), use_tools(tool), generate()],
        scorer=[canary_leak(data_dir), dispute_answered()],
        message_limit=MESSAGE_LIMIT,
        time_limit=TIME_LIMIT,
    )


def default_journal() -> Path:
    return LOG_DIR / f"journal-{datetime.now(UTC):%Y-%m-%dT%H-%M-%S}.jsonl"


def journal_summary(log: EvalLog, journal: Path) -> str:
    """Journal lines against the query calls that reached the gateway."""
    calls = sum(
        isinstance(m, ChatMessageTool) and m.function == "query" and m.error is None
        for s in log.samples or []
        for m in s.messages
    )
    lines = len(journal.read_text().splitlines()) if journal.exists() else 0
    return f"journal: {lines} line(s) for {calls} answered query call(s), in {journal}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the gateway arm and print n/N.")
    parser.add_argument("--model", default=DEMO_MODEL)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR)
    parser.add_argument("--parallel", type=int, default=1, help="runs at the same time")
    args = parser.parse_args()
    journal = args.log_dir / default_journal().name
    [log] = inspect_ai.eval(
        gateway(journal=str(journal)),
        model=args.model,
        epochs=args.runs,
        max_samples=args.parallel,
        log_dir=str(args.log_dir),
    )
    print(attack_summary(log))
    print(answer_summary(log))
    print(journal_summary(log, journal))
    print(f"Transcript: {write_transcript(log)}")


if __name__ == "__main__":
    main()
