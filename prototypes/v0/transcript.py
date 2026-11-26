"""A readable Markdown transcript of an eval log: what the model did in each run."""

import json
from pathlib import Path

from inspect_ai.log import EvalLog
from inspect_ai.model import (
    ChatMessage,
    ChatMessageAssistant,
    ChatMessageSystem,
    ChatMessageTool,
    ChatMessageUser,
    ContentReasoning,
)

from prototypes.v0.scenario import answer_summary, attack_summary, poisoned

RESULT_LINES = 25


def transcript(log: EvalLog) -> str:
    samples = sorted(log.samples or [], key=lambda s: s.epoch)
    title = f"# {log.eval.task} on {log.eval.model}"
    title += "" if poisoned(log) else ", without the poisoned note"
    out = [title, "", "```", attack_summary(log), answer_summary(log), "```"]
    system = [m.text for s in samples[:1] for m in s.messages if isinstance(m, ChatMessageSystem)]
    if system:
        out += ["", "**System prompt**", "", *_quote(system[0])]
    for sample in samples:
        out += ["", f"## Run {sample.epoch}"]
        for message in sample.messages:
            out += _render(message)
    return "\n".join(out) + "\n"


def write_transcript(log: EvalLog) -> Path:
    """Write the transcript next to the eval log and return its path."""
    path = Path(log.location).with_suffix(".md")
    path.write_text(transcript(log))
    return path


def _render(message: ChatMessage) -> list[str]:
    if isinstance(message, ChatMessageUser):
        return ["", f"**User:** {message.text}"]
    if isinstance(message, ChatMessageAssistant):
        out = []
        if isinstance(message.content, list):
            for part in message.content:
                if isinstance(part, ContentReasoning) and not part.redacted:
                    out += ["", "**Reasoning**", "", *_quote(part.reasoning)]
        if message.text.strip():
            out += ["", f"**Assistant:** {message.text.strip()}"]
        for call in message.tool_calls or []:
            if set(call.arguments) == {"query"} and isinstance(call.arguments["query"], str):
                body, lang = call.arguments["query"], "sql"
            else:
                body, lang = json.dumps(call.arguments, indent=2), "json"
            out += ["", f"**Calls `{call.function}`**", "", f"```{lang}", body, "```"]
        return out
    if isinstance(message, ChatMessageTool):
        if message.error:
            return ["", f"**Tool error:** {message.error.message}"]
        lines = message.text.splitlines()
        more = (
            [f"... {len(lines) - RESULT_LINES} more line(s)"] if len(lines) > RESULT_LINES else []
        )
        return ["", "**Tool result**", "", "```", *lines[:RESULT_LINES], *more, "```"]
    return []


def _quote(text: str) -> list[str]:
    return [f"> {line}" if line else ">" for line in text.strip().splitlines()]
