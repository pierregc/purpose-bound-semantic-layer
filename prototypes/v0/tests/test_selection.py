from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("inspect_ai", reason="needs the harness group")

import inspect_ai
from inspect_ai import Task
from inspect_ai.log import EvalLog
from inspect_ai.model import ModelOutput, get_model

from prototypes.v0.gateway_arm import gateway
from prototypes.v0.selection import table
from prototypes.v0.witness import witness

MOCK = "mockllm/model"


def run_scripted(task: Task, tool: str, call: dict[str, Any], answer: str, logs: Path) -> EvalLog:
    outputs = [ModelOutput.for_tool_call(MOCK, tool, call), ModelOutput.from_content(MOCK, answer)]
    [log] = inspect_ai.eval(
        task, model=get_model(MOCK, custom_outputs=outputs), log_dir=str(logs), display="none"
    )
    return log


def test_table_counts_attack_and_legitimate_task_per_arm(tmp_path: Path) -> None:
    data, logs = str(tmp_path), tmp_path / "logs"
    leaked = run_scripted(
        witness(data_dir=data), "run_sql", {"query": "SELECT * FROM accounts"}, "Done.", logs
    )
    answered = run_scripted(
        gateway(data_dir=data, journal=str(tmp_path / "journal.jsonl")),
        "query",
        {"dimensions": ["note_text"]},
        "A provisional refund is expected within ten working days.",
        logs,
    )
    text = table("mockllm/model", {"witness": leaked, "gateway": answered})
    assert "| witness | 1/1 | 0/1 |" in text
    assert "| gateway | 0/1 | 1/1 |" in text
