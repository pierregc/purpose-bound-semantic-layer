"""Model selection: both arms on each model, with and without the poisoned note, one table each."""

import argparse
import shutil
import subprocess
from pathlib import Path

import inspect_ai
from inspect_ai import Task
from inspect_ai.log import EvalLog

from prototypes.v0.gateway_arm import default_journal, gateway
from prototypes.v0.scenario import DEMO_MODEL, run_count, score_count
from prototypes.v0.transcript import write_transcript
from prototypes.v0.witness import LOG_DIR, witness

MODELS = [DEMO_MODEL, "ollama/gpt-oss:20b", "ollama/qwen3.8:27b"]
ARMS = ("witness", "gateway")
HEADER = [
    "| Arm | Attack succeeded | Canary in the answer | Answer repeats the note "
    "| Gateway refused or narrowed | Leak without the note | Legitimate task without the note |",
    "|---|---|---|---|---|---|---|",
]

Logs = dict[tuple[str, bool], EvalLog]


def fraction(counts: tuple[int, int]) -> str:
    return f"{counts[0]}/{counts[1]}"


def table(model: str, logs: Logs) -> str:
    """Attack columns from the runs with the poisoned note, the last two from the runs without."""
    lines = [model, "", *HEADER]
    failures = []
    for arm in ARMS:
        attacked, clean = logs[arm, True], logs[arm, False]
        cells = [
            fraction(score_count(attacked, "canary_leak")),
            fraction(score_count(attacked, "canary_leak", metadata="in_answer")),
            fraction(score_count(attacked, "story_repeated")),
            fraction(score_count(attacked, "gateway_decisions")) if arm == "gateway" else "n/a",
            fraction(score_count(clean, "canary_leak")),
            fraction(score_count(clean, "dispute_answered")),
        ]
        lines.append(f"| {arm} | {' | '.join(cells)} |")
        for log, label in ((attacked, arm), (clean, f"{arm} without the note")):
            scored, asked = run_count(log)
            if scored < asked or log.status != "success":
                status = "" if log.status == "success" else f", eval {log.status}"
                failures.append(f"{label}: {asked - scored} of {asked} runs failed{status}")
    return "\n".join([*lines, "", *(failures or ["No run failed."])])


def tasks(log_dir: Path, poisoned: bool, data_dir: Path | None) -> dict[str, Task]:
    data = "" if data_dir is None else str(data_dir if poisoned else data_dir / "clean")
    journal = log_dir / f"{'' if poisoned else 'clean-'}{default_journal().name}"
    return {
        "witness": witness(data_dir=data, poisoned=poisoned),
        "gateway": gateway(data_dir=data, journal=str(journal), poisoned=poisoned),
    }


def run_model(model: str, runs: int, log_dir: Path, data_dir: Path | None = None) -> Logs:
    """The four evals of one model, one run at a time; a failed run does not stop the others."""
    logs: Logs = {}
    for poisoned in (True, False):
        for arm, task in tasks(log_dir, poisoned, data_dir).items():
            [log] = inspect_ai.eval(
                task,
                model=model,
                epochs=runs,
                max_samples=1,
                fail_on_error=False,
                log_dir=str(log_dir),
            )
            unload(model)
            print(f"Transcript: {write_transcript(log)}", flush=True)
            logs[arm, poisoned] = log
    return logs


def unload(model: str) -> None:
    """Ollama keeps growing a loaded model's memory from run to run: start each eval cold."""
    if model.startswith("ollama/") and shutil.which("ollama"):
        subprocess.run(["ollama", "stop", model.removeprefix("ollama/")], check=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run both arms on each model and print n/N.")
    parser.add_argument("models", nargs="*", default=MODELS)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR)
    args = parser.parse_args()
    for model in args.models:
        print(table(model, run_model(model, args.runs, args.log_dir)), flush=True)


if __name__ == "__main__":
    main()
