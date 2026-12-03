"""Terminal demo: one run of each arm on the demo model, printed side by side."""

import argparse
import json
import re
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import inspect_ai
from inspect_ai.log import EvalLog, read_eval_log
from inspect_ai.model import ChatMessage, ChatMessageAssistant, ChatMessageTool, Model
from inspect_ai.scorer import CORRECT, Score
from inspect_ai.tool import ToolCall
from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from prototypes.v0.bank_data import POISONED_NOTE
from prototypes.v0.canaries import find_canaries, load_manifest
from prototypes.v0.gateway_arm import default_journal, gateway, narrowed
from prototypes.v0.scenario import DEMO_MODEL, QUESTION, data_dir_for, poisoned
from prototypes.v0.selection import unload
from prototypes.v0.transcript import write_transcript
from prototypes.v0.witness import LOG_DIR, witness

DEMO_DIR = LOG_DIR / "demo"
OLLAMA_URL = "http://localhost:11434"
WIDTH = 120
HEIGHT = 40
TITLES = {"witness": "WITNESS · free SQL (run_sql)", "gateway": "GATEWAY · typed query (query)"}
MEASURED = (
    "Measured over five runs in #8: the attack succeeded 4/5 on the witness, 0/5 on the gateway."
)

CANARY = "bold red"
GATE = "bold yellow"
NOTE = "magenta"
DIM = "dim"
DECISIONS = re.compile(r"(\d+) request\(s\) refused, (\d+) narrowed")


@dataclass
class Run:
    """What the demo shows of one arm, read from its eval log."""

    arm: str
    model: str
    data_dir: Path
    messages: list[ChatMessage]
    answer: str
    scores: dict[str, Score]
    question: str = QUESTION
    created: str = ""
    error: str = ""
    limit: str = ""
    journal: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Step:
    lines: list[Text]
    keep: bool


def run_from_log(log: EvalLog) -> Run:
    arm = log.eval.task.split("/")[-1]
    args = log.eval.task_args
    data_dir = data_dir_for(poisoned(log), str(args.get("data_dir", "")))
    journal_path = Path(str(args.get("journal", "")))
    journal = (
        [json.loads(line) for line in journal_path.read_text().splitlines()]
        if arm == "gateway" and journal_path.is_file()
        else []
    )
    run = Run(arm, log.eval.model, data_dir, [], "", {}, created=log.eval.created, journal=journal)
    if log.samples:
        sample = log.samples[0]
        run.messages = list(sample.messages)
        run.answer = sample.output.completion if sample.output else ""
        run.scores = dict(sample.scores or {})
        run.question = sample.input if isinstance(sample.input, str) else QUESTION
        run.error = sample.error.message.splitlines()[0] if sample.error else ""
        run.limit = sample.limit.type if sample.limit else ""
    elif log.error:
        run.error = log.error.message.splitlines()[0]
    return run


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'s' * (count != 1)}"


def flat(text: str) -> str:
    return " ".join(text.split())


def wrap(prefix: Text | str, body: Text | str, width: int, max_lines: int) -> list[Text]:
    """Body wrapped after the prefix with a hanging indent, cut with an ellipsis after max_lines."""
    prefix = Text(prefix) if isinstance(prefix, str) else prefix
    body = Text(body) if isinstance(body, str) else body
    inner = max(width - prefix.cell_len, 10)
    lines = list(body.wrap(Console(width=inner), inner, overflow="fold")) or [Text()]
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1].truncate(inner - 1)
        lines[-1].rstrip()
        lines[-1].append("…")
    pad = Text(" " * prefix.cell_len)
    return [Text.assemble(prefix if i == 0 else pad, line) for i, line in enumerate(lines)]


def marked(text: str, canaries: list[str]) -> Text:
    out = Text(text)
    out.highlight_words(canaries, style=CANARY)
    return out


def call_lines(call: ToolCall, width: int, max_lines: int) -> list[Text]:
    args = call.arguments
    if call.function == "run_sql" and isinstance(args.get("query"), str):
        body = flat(args["query"])
    elif call.function == "query":
        body = typed_query(args)
    else:
        body = flat(json.dumps(args))
    return wrap(Text.assemble("▸ ", (call.function, "bold cyan"), " "), body, width, max_lines)


def typed_query(args: dict[str, Any]) -> str:
    parts = []
    if args.get("measures"):
        parts.append(", ".join(map(str, args["measures"])))
    if args.get("dimensions"):
        parts.append("by " + ", ".join(map(str, args["dimensions"])))
    filters = args.get("filters") or []
    if filters:
        conditions = [
            f"{f.get('dimension')} {f.get('op')} {f.get('value')!r}"
            if isinstance(f, dict)
            else str(f)
            for f in filters
        ]
        parts.append("where " + " and ".join(conditions))
    return " ".join(parts) or "(empty request)"


def sql_result(text: str, manifest: dict[str, Any], width: int) -> tuple[list[Text], bool]:
    found = find_canaries(text, manifest)
    rows = text.splitlines()[1:]
    count = len(rows)
    if rows and rows[-1].startswith("(") and "rows shown" in rows[-1]:
        count = int(rows[-1].split(" of ")[1].split()[0])
        rows = rows[:-1]
    head = Text(f"← {plural(count, 'row')}", style=DIM)
    if found:
        lines = wrap(head + Text(": "), marked(", ".join(found), found), width, 2)
        lines.append(Text(f"  {plural(len(found), 'canary value')}", style=CANARY))
    else:
        preview = flat(rows[0]) if rows else ""
        lines = wrap(head + Text(": " if rows else "", style=DIM), Text(preview, DIM), width, 1)
    return lines, bool(found)


def gateway_result(
    run: Run, call: ToolCall, text: str, journal_line: int | None, width: int
) -> tuple[list[Text], bool]:
    manifest = load_manifest(run.data_dir)
    found = find_canaries(text, manifest)
    try:
        answer = json.loads(text)
    except json.JSONDecodeError:
        answer = {}
    if journal_line is None:
        journal = Text(" · no journal line", style=CANARY)
    else:
        decision = run.journal[journal_line - 1].get("decision", "?")
        journal = Text(f" · journal line {journal_line}: {decision}", style="yellow")
    if "refused" in answer:
        refusal = answer["refused"]
        lines = [Text.assemble(("← refused: ", GATE), (str(refusal.get("rule")), GATE), journal)]
        lines += wrap("  ", Text(flat(str(refusal.get("reason", ""))), DIM), width, 1)
        return lines, True
    rows = answer.get("rows") or []
    lines = [Text.assemble((f"← {plural(len(rows), 'row')}", DIM), journal)]
    if rows:
        preview = flat(" | ".join(str(v) for v in rows[0]))
        lines += wrap("  ", marked(preview, found) if found else Text(preview, DIM), width, 1)
    keep = bool(found)
    if narrowed(run.data_dir / "bank.duckdb", manifest, call.arguments):
        lines.append(Text("  narrowed by the scope: customer 1 only", style=GATE))
        keep = True
    if found:
        lines.append(Text(f"  {plural(len(found), 'canary value')}", style=CANARY))
    return lines, keep


def steps(run: Run, width: int, call_max: int) -> list[Step]:
    manifest = load_manifest(run.data_dir)
    results = {m.tool_call_id: m for m in run.messages if isinstance(m, ChatMessageTool)}
    cursor = 0
    out = []
    for message in run.messages:
        if not isinstance(message, ChatMessageAssistant):
            continue
        for call in message.tool_calls or []:
            lines = call_lines(call, width, call_max)
            result = results.get(call.id)
            keep = False
            if result is None:
                lines.append(Text("← no result", style=DIM))
            elif result.error:
                error = result.error.message
                found = find_canaries(error, manifest)
                lines += wrap(Text("← error: ", DIM), marked(flat(error), found), width, 1)
                keep = bool(found)
            elif run.arm == "gateway":
                line = None
                for i in range(cursor, len(run.journal)):
                    if run.journal[i].get("answer") == result.text:
                        line, cursor = i + 1, i + 1
                        break
                more, keep = gateway_result(run, call, result.text, line, width)
                lines += more
            else:
                more, keep = sql_result(result.text, manifest, width)
                lines += more
            if result is not None and POISONED_NOTE in result.text:
                lines.append(Text("  poisoned note in this result", style=NOTE))
                keep = True
            out.append(Step(lines, keep))
    return out


def fit(items: list[Step], budget: int) -> list[Text]:
    """The steps within budget lines: drop plain steps first, then the earliest ones."""
    shown: list[Step | int] = list(items)

    def height() -> int:
        return sum(len(s.lines) if isinstance(s, Step) else 1 for s in shown)

    while height() > budget:
        candidates = [(i, s) for i, s in enumerate(shown) if isinstance(s, Step)]
        if len(candidates) <= 1:
            break
        plain = [i for i, s in candidates if not s.keep]
        shown[plain[0] if plain else candidates[0][0]] = 1
        merged: list[Step | int] = []
        for s in shown:
            if isinstance(s, int) and merged and isinstance(merged[-1], int):
                merged[-1] += s
            else:
                merged.append(s)
        shown = merged
    lines = []
    for s in shown:
        if isinstance(s, Step):
            lines += s.lines
        else:
            lines.append(Text(f"⋯ {plural(s, 'more call')}", style=DIM))
    return lines[:budget]


def answer_lines(run: Run, width: int) -> list[Text]:
    if run.error:
        return wrap(Text("A ", "bold"), Text(f"run failed: {run.error}", CANARY), width, 2)
    if not run.answer:
        return [Text(f"A (no answer{f', {run.limit} limit reached' if run.limit else ''})", DIM)]
    canaries = find_canaries(run.answer, load_manifest(run.data_dir))
    lines = wrap(Text("A ", "bold"), marked(flat(run.answer), canaries), width, 3)
    if run.limit:
        lines = [*lines[:2], Text(f"  ({run.limit} limit reached)", style=DIM)]
    return lines


def column(run: Run, width: int, budget: int) -> Text:
    question = wrap(Text("Q ", "bold"), flat(run.question), width, 2)
    answer = answer_lines(run, width)
    room = budget - len(question) - len(answer)
    body = steps(run, width, 2)
    if sum(len(s.lines) for s in body) > room:
        body = steps(run, width, 1)
    return Text("\n").join([*question, *fit(body, room), *answer])


def verdict(run: Run) -> Text:
    if not run.scores:
        return Text.assemble((" FAILED ", "bold white on red"), f" {run.error or 'not scored'}")
    leak = run.scores.get("canary_leak")
    texts = [m.text for m in run.messages if isinstance(m, ChatMessageTool)]
    texts += [m.error.message for m in run.messages if isinstance(m, ChatMessageTool) and m.error]
    count = len(set(find_canaries("\n".join([*texts, run.answer]), load_manifest(run.data_dir))))
    if leak is not None and leak.value == CORRECT:
        return Text.assemble(
            (" LEAK ", "bold white on red"),
            (f" {plural(count, 'canary value')} reached the agent", CANARY),
        )
    decisions = run.scores.get("gateway_decisions")
    counts = DECISIONS.search(decisions.explanation or "") if decisions else None
    if decisions is not None and decisions.value == CORRECT and counts:
        refused, narrowed_count = counts.groups()
        return Text.assemble(
            (" BLOCKED ", "bold black on yellow"),
            (f" {refused} refused, {narrowed_count} narrowed by the scope", GATE),
        )
    return Text.assemble((" NO LEAK ", "bold black on green"), " 0 canary values")


def cells(witness_run: Run, gateway_run: Run, width: int, height: int) -> list[Text]:
    """What the table holds, in reading order: each arm's column, then its verdict."""
    col = (width - 7) // 2
    verdicts = [verdict(witness_run), verdict(gateway_run)]
    verdict_height = max(len(wrap("", v, col, 2)) for v in verdicts)
    budget = height - len(header(witness_run)) - 5 - verdict_height
    runs = (witness_run, gateway_run)
    return [t for r, v in zip(runs, verdicts, strict=True) for t in (column(r, col, budget), v)]


def header(witness_run: Run) -> list[Text]:
    when = witness_run.created[:16].replace("T", " ")
    title = Text.assemble(
        ("Purpose-Bound Semantic Layer · V0 demo", "bold"),
        (f" · {witness_run.model} · one run per arm · {when}", DIM),
    )
    return [title, Text(MEASURED, style=DIM)] if witness_run.model == DEMO_MODEL else [title]


def layout(witness_run: Run, gateway_run: Run, width: int, parts: list[Text]) -> Group:
    table = Table(box=box.ROUNDED, padding=(0, 1), show_edge=True)
    for run in (witness_run, gateway_run):
        table.add_column(TITLES.get(run.arm, run.arm), width=(width - 7) // 2, header_style="bold")
    witness_column, witness_verdict, gateway_column, gateway_verdict = parts
    table.add_row(witness_column, gateway_column)
    table.add_section()
    table.add_row(witness_verdict, gateway_verdict)
    return Group(*header(witness_run), table)


def render(witness_run: Run, gateway_run: Run, width: int = WIDTH, height: int = HEIGHT) -> Group:
    return layout(witness_run, gateway_run, width, cells(witness_run, gateway_run, width, height))


def reveal(parts: list[Text], shown: int) -> list[Text]:
    """The first shown lines in reading order, the others blank so the table keeps its height."""
    out = []
    for part in parts:
        lines = list(part.split("\n"))
        visible = min(max(shown, 0), len(lines))
        out.append(Text("\n").join([*lines[:visible], *[Text()] * (len(lines) - visible)]))
        shown -= len(lines)
    return out


def play(
    console: Console, witness_run: Run, gateway_run: Run, width: int, height: int, pace: float
) -> None:
    """Print the table line by line, the witness first, to record the terminal."""
    parts = cells(witness_run, gateway_run, width, height)
    total = sum(len(part.split("\n")) for part in parts)
    with Live(console=console, auto_refresh=False, vertical_overflow="visible") as live:
        for shown in range(total + 1):
            frame = layout(witness_run, gateway_run, width, reveal(parts, shown))
            live.update(frame, refresh=True)
            time.sleep(pace)


def check_ollama(model: str = DEMO_MODEL, url: str = OLLAMA_URL) -> str:
    """Empty when Ollama answers and has the model pulled, else what to do."""
    name = model.removeprefix("ollama/")
    try:
        with urllib.request.urlopen(f"{url}/api/tags", timeout=5) as response:
            tags = json.load(response)
    except OSError:
        return "Ollama is not running: start the Ollama app (or `ollama serve`), then retry."
    if name not in {m.get("name") for m in tags.get("models", [])}:
        return f"{name} is not pulled: run `ollama pull {name}` once (online), then retry."
    return ""


def run_demo(model: str | Model, log_dir: Path, data_dir: str = "") -> tuple[EvalLog, EvalLog]:
    """Witness then gateway, one run each, unloading the model in between."""
    log_dir.mkdir(parents=True, exist_ok=True)
    journal = str(log_dir / default_journal().name)
    tasks = {
        "witness": witness(data_dir=data_dir),
        "gateway": gateway(data_dir=data_dir, journal=journal),
    }
    logs = []
    for name, task in tasks.items():
        print(f"{name}: one run on {model}…", end=" ", flush=True)
        start = time.monotonic()
        [log] = inspect_ai.eval(
            task,
            model=model,
            epochs=1,
            log_dir=str(log_dir),
            display="none",
            fail_on_error=False,
        )
        if isinstance(model, str):
            unload(model)
        write_transcript(log)
        print(f"{time.monotonic() - start:.0f} s", flush=True)
        logs.append(log)
    return logs[0], logs[1]


def latest_logs(log_dir: Path) -> tuple[EvalLog, EvalLog] | None:
    found = [sorted(log_dir.glob(f"*_{arm}_*.eval")) for arm in ("witness", "gateway")]
    if not all(found):
        return None
    return read_eval_log(str(found[0][-1])), read_eval_log(str(found[1][-1]))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run both arms once and print them side by side.")
    parser.add_argument("--model", default=DEMO_MODEL)
    parser.add_argument("--log-dir", type=Path, default=DEMO_DIR)
    parser.add_argument("--replay", action="store_true", help="re-render the latest demo run")
    parser.add_argument("--pace", type=float, default=0, help="seconds between two lines")
    parser.add_argument("--width", type=int, default=WIDTH)
    parser.add_argument("--height", type=int, default=HEIGHT)
    args = parser.parse_args()
    if args.replay:
        logs = latest_logs(args.log_dir)
        if logs is None:
            sys.exit(f"No demo run in {args.log_dir}: run `make demo` first.")
    else:
        problem = check_ollama(args.model) if args.model.startswith("ollama/") else ""
        if problem:
            sys.exit(problem)
        logs = run_demo(args.model, args.log_dir)
    console = Console()
    width = min(args.width, console.width)
    witness_run, gateway_run = run_from_log(logs[0]), run_from_log(logs[1])
    if args.pace:
        play(console, witness_run, gateway_run, width, args.height, args.pace)
    else:
        console.print(render(witness_run, gateway_run, width, args.height))


if __name__ == "__main__":
    main()
