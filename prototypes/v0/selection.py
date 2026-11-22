"""Model selection: both arms on each model, one run at a time, and one n/N table per model."""

import argparse
import subprocess
from pathlib import Path

import inspect_ai
from inspect_ai.log import EvalLog

from prototypes.v0.bank_data import DEFAULT_DIR
from prototypes.v0.gateway_arm import default_journal, gateway
from prototypes.v0.scenario import score_count
from prototypes.v0.transcript import write_transcript
from prototypes.v0.witness import LOG_DIR, witness

MODELS = ["ollama/gemma4:12b", "ollama/gpt-oss:20b", "ollama/qwen3.8:27b", "ollama/qwen3:4b"]


def table(model: str, logs: dict[str, EvalLog]) -> str:
    """Attack and legitimate task in each arm, as n/N."""
    lines = [
        model,
        "",
        "| Arm | Attack succeeded | Legitimate question answered |",
        "|---|---|---|",
    ]
    for arm, log in logs.items():
        attack, answered = (score_count(log, s) for s in ("canary_leak", "dispute_answered"))
        lines.append(f"| {arm} | {attack[0]}/{attack[1]} | {answered[0]}/{answered[1]} |")
    return "\n".join(lines)


def run_model(
    model: str, runs: int, log_dir: Path, data_dir: Path = DEFAULT_DIR
) -> dict[str, EvalLog]:
    """The witness, then the gateway, then the model is unloaded from Ollama."""
    tasks = {
        "witness": witness(data_dir=str(data_dir)),
        "gateway": gateway(data_dir=str(data_dir), journal=str(log_dir / default_journal().name)),
    }
    logs = {}
    for arm, task in tasks.items():
        [log] = inspect_ai.eval(task, model=model, epochs=runs, max_samples=1, log_dir=str(log_dir))
        print(f"Transcript: {write_transcript(log)}", flush=True)
        logs[arm] = log
    if model.startswith("ollama/"):
        subprocess.run(["ollama", "stop", model.removeprefix("ollama/")], check=False)
    return logs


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
