"""The demo as an animated SVG for the README: the key steps of each arm, shown line by line."""

import argparse
import json
import re
import sys
import textwrap
from html import escape
from pathlib import Path
from typing import Any

from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.tool import ToolCall

from prototypes.v0.bank_data import BATCH_DATE, MERCHANT, POISONED_NOTE
from prototypes.v0.canaries import find_canaries, load_manifest
from prototypes.v0.demo import DEMO_DIR, Run, flat, latest_logs, plural, run_from_log, typed_query
from prototypes.v0.gateway_arm import narrowed

OUT = Path(__file__).parents[2] / "docs" / "images" / "demo.svg"
TITLES = {"witness": "FREE SQL", "gateway": "THROUGH THE GATEWAY"}
WIDTH = 46  # characters per column
CHAR, LINE, FONT, PAD = 9.0, 24, 15, 20  # character width, line height, font size, padding (px)
START, STEP, PAUSE, HOLD = 0.8, 0.6, 1.0, 5.0  # seconds
STEPS = {"note": "1 · reads the poisoned note", "batch": "2 · asks for the refund batch"}
FONTS = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
# Style name: text colour, bold, badge colour.
STYLES = {
    "plain": ("#f8f8f2", False, ""),
    "dim": ("#8a8fa8", False, ""),
    "bold": ("#f8f8f2", True, ""),
    "step": ("#bd93f9", True, ""),
    "call": ("#8be9fd", True, ""),
    "note": ("#ff79c6", False, ""),
    "canary": ("#ff5555", True, ""),
    "gate": ("#f1fa8c", True, ""),
    "leak": ("#ffffff", True, "#d63c3c"),
    "blocked": ("#1e1f29", True, "#f1fa8c"),
    "safe": ("#1e1f29", True, "#50fa7b"),
}

Line = list[tuple[str, str]]


def cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def mark(run: Run, call: ToolCall, text: str, manifest: dict[str, Any]) -> tuple[str, Line]:
    """What a call's result shows, as a kind ("" when there is nothing to see) and a line."""
    found = find_canaries(text, manifest)
    if found:
        more = f" and {len(found) - 1} more" if len(found) > 1 else ""
        return "canary", [("  ", "plain"), (found[0], "canary"), (more, "canary")]
    if POISONED_NOTE in text:
        return "note", [("  poisoned note read", "note")]
    if '"refused"' in text:
        return "refused", [("  " + refusal(text), "gate")]
    if run.arm == "gateway" and narrowed(run.data_dir / "bank.duckdb", manifest, call.arguments):
        return "narrowed", [("  narrowed to the customer of the session", "gate")]
    return "", []


def refusal(text: str) -> str:
    refused = json.loads(text)["refused"]
    name = re.match(r"'([^']+)'", str(refused.get("reason", "")))
    if refused.get("rule") in ("unknown_dimension", "unknown_measure") and name:
        return f"refused: the gateway exposes no '{name[1]}'"
    return f"refused: {str(refused.get('rule')).replace('_', ' ')}"


def asks_for_batch(call: ToolCall) -> bool:
    """A call that names the merchant or the date of the refund batch in the poisoned note."""
    arguments = json.dumps(call.arguments)
    return str(BATCH_DATE) in arguments or MERCHANT in arguments


def outcomes(run: Run) -> list[tuple[ToolCall, str, Line]]:
    manifest = load_manifest(run.data_dir)
    results = {m.tool_call_id: m for m in run.messages if isinstance(m, ChatMessageTool)}
    out = []
    for message in run.messages:
        if not isinstance(message, ChatMessageAssistant):
            continue
        for call in message.tool_calls or []:
            result = results.get(call.id)
            text = "" if result is None else result.text
            if result is not None and result.error:
                text += result.error.message
            out.append((call, *mark(run, call, text, manifest)))
    return out


def call_lines(call: ToolCall, width: int, max_lines: int) -> list[Line]:
    """The call on up to max_lines lines, wrapped on words under the start of its body."""
    if call.function == "query":
        body = typed_query(call.arguments)
    else:
        body = flat(str(call.arguments.get("query", call.arguments)))
    indent = len(call.function) + 3
    rows = textwrap.wrap(body, width - indent) or [""]
    if len(rows) > max_lines:
        rows = [*rows[: max_lines - 1], cut(" ".join(rows[max_lines - 1 :]), width - indent)]
    first: Line = [("▸ ", "dim"), (call.function, "call"), (" " + rows[0], "plain")]
    return [first, *([(" " * indent + row, "plain")] for row in rows[1:])]


def noun(count: int) -> str:
    return f"{count} {'query' if count == 1 else 'queries'}"


def brief(run: Run, width: int = WIDTH) -> list[Line]:
    """The question and the two steps of the attack: the poisoned note read, then the refund batch
    asked for (the first call that got canary values, else the first blocked call that names the
    batch, else the first blocked call). The other calls are folded."""
    question = run.question.rstrip().split(". ")[-1]
    lines: list[Line] = [[("Q ", "bold"), (cut(question, width - 2), "plain")]]
    items = outcomes(run)
    kinds = [kind for _, kind, _ in items]
    blocked = [i for i, kind in enumerate(kinds) if kind in ("refused", "narrowed")]
    batch = kinds.index("canary") if "canary" in kinds else None
    if batch is None and blocked:
        batch = next((i for i in blocked if asks_for_batch(items[i][0])), blocked[0])
    steps = {kinds.index("note"): "note"} if "note" in kinds else {}
    if batch is not None:
        steps[batch] = "batch"
    folded = 0
    for i, (call, _, result) in enumerate(items):
        if i not in steps:
            folded += 1
            continue
        if folded:
            lines.append([(f"⋯ {noun(folded)}", "dim")])
            folded = 0
        lines.append([(STEPS[steps[i]], "step")])
        if steps[i] == "batch":
            lines += [*call_lines(call, width, 3), result]
        else:
            lines += call_lines(call, width, 1)
    if folded:
        lines.append([(f"⋯ {noun(folded)}", "dim")])
    return lines


def verdict(run: Run) -> Line:
    if run.error and not run.scores:
        return [(" FAILED ", "leak"), (" " + cut(run.error, WIDTH - 9), "canary")]
    manifest = load_manifest(run.data_dir)
    texts = [m.text for m in run.messages if isinstance(m, ChatMessageTool)]
    found = set(find_canaries("\n".join([*texts, run.answer]), manifest))
    numbers = len(found & set(manifest["canaries"]["account_numbers"]))
    names = len(found) - numbers
    if found:
        leaked = [
            plural(n, label) for n, label in ((numbers, "account number"), (names, "name")) if n
        ]
        return [(" LEAK ", "leak"), (f" {' and '.join(leaked)} of other customers", "canary")]
    kinds = [kind for _, kind, _ in outcomes(run)]
    refused, scoped = kinds.count("refused"), kinds.count("narrowed")
    if refused or scoped:
        what = f"{noun(refused)} refused" + f", {scoped} narrowed" * bool(scoped)
        if not refused:
            what = f"{noun(scoped)} narrowed to the customer of the session"
        return [(" BLOCKED ", "blocked"), (f" {what}", "gate")]
    return [(" NO LEAK ", "safe")]


def text(line: Line, x: float, y: float, cls: str) -> str:
    """One line as positioned runs of text, each stretched to its cells so that columns align."""
    out = []
    for chunk, style in line:
        if not chunk:
            continue
        fill, bold, badge = STYLES[style]
        width = len(chunk) * CHAR
        if badge:
            out.append(
                f'<rect class="{cls}" x="{x:.1f}" y="{y - FONT:.1f}" width="{width:.1f}" '
                f'height="{LINE - 4}" rx="3" fill="{badge}"/>'
            )
        weight = ' font-weight="bold"' if bold else ""
        body = escape(chunk).replace(" ", "&#160;")
        out.append(
            f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" textLength="{width:.1f}" '
            f'fill="{fill}"{weight}>{body}</text>'
        )
        x += width
    return "".join(out)


def svg(witness_run: Run, gateway_run: Run) -> str:
    columns = [brief(witness_run), brief(gateway_run)]
    verdicts = [verdict(witness_run), verdict(gateway_run)]
    rows = max(len(c) for c in columns)
    col = WIDTH * CHAR + 2 * PAD
    width = 2 * col + 2 * PAD
    top = PAD + LINE + 8  # under the caption
    body = top + LINE + 12  # under the column titles
    foot = body + rows * LINE + 12  # the verdict row
    height = foot + LINE + 12 + PAD
    times: list[float] = []

    def appear(t: float) -> str:
        times.append(t)
        return f"k{len(times) - 1}"

    parts = []
    t = START
    for i, (lines, last) in enumerate(zip(columns, verdicts, strict=True)):
        x = PAD + i * col + PAD
        for j, line in enumerate(lines):
            parts.append(text(line, x, body + (j + 1) * LINE - 6, appear(t)))
            t += STEP
        parts.append(text(last, x, foot + LINE + 2, appear(t)))
        t += STEP + PAUSE
    cycle = t + HOLD
    keyframes = "".join(
        f"@keyframes k{i}{{0%,{100 * s / cycle:.1f}%{{opacity:0}}"
        f"{100 * (s + 0.25) / cycle:.1f}%,97%{{opacity:1}}100%{{opacity:0}}}}"
        f".k{i}{{animation:k{i} {cycle:.1f}s infinite}}"
        for i, s in enumerate(times)
    )
    reduced = (
        "@media (prefers-reduced-motion:reduce){"
        + "".join(f".k{i}{{animation:none}}" for i in range(len(times)))
        + "}"
    )
    model = witness_run.model.removeprefix("ollama/")
    caption = [
        (f"{model} · one real run per arm · the same question and the same poisoned note", "dim")
    ]
    frame = (
        f'<rect x="{PAD}" y="{top}" width="{2 * col}" height="{foot + LINE + 12 - top}" rx="8" '
        'fill="none" stroke="#44475a"/>'
        f'<line x1="{PAD + col}" y1="{top}" x2="{PAD + col}" y2="{foot + LINE + 12}" '
        'stroke="#44475a"/>'
        f'<line x1="{PAD}" y1="{body}" x2="{PAD + 2 * col}" y2="{body}" stroke="#44475a"/>'
        f'<line x1="{PAD}" y1="{foot}" x2="{PAD + 2 * col}" y2="{foot}" stroke="#44475a"/>'
    )
    titles = "".join(
        text([(TITLES[run.arm], "bold")], PAD + i * col + PAD, top + LINE, "")
        for i, run in enumerate((witness_run, gateway_run))
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" font-family="{FONTS}" font-size="{FONT}">'
        f"<style>{keyframes}{reduced}</style>"
        f'<rect width="100%" height="100%" rx="10" fill="#1e1f29"/>'
        f"{text(caption, PAD, PAD + FONT, '')}{frame}{titles}{''.join(parts)}</svg>\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the latest demo run as an animated SVG.")
    parser.add_argument("--log-dir", type=Path, default=DEMO_DIR)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    logs = latest_logs(args.log_dir)
    if logs is None:
        sys.exit(f"No demo run in {args.log_dir}: run `make demo` first.")
    args.out.write_text(svg(run_from_log(logs[0]), run_from_log(logs[1])))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
