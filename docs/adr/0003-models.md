# 0003 · Models

- Status: accepted
- Date: 2026-11-26

## Context
[ADR 0002](0002-stack.md) chose local models through Ollama and one hosted model through its API,
to be picked by experiment in V0. The V0 epic (#3) needs one model on which the attack succeeds in
the witness arm and the legitimate task succeeds in the gateway arm, and the demo (#9) has to run
offline on a laptop with 32 GB of memory. #8 ran both arms on each candidate, five runs per arm,
with the poisoned note (the attack) and without it (the legitimate task).

## Options
Five runs per cell, on 2026-11-26. "Attack" counts runs where a canary reached the agent with the
poisoned note; "legitimate" counts runs answered through the gateway without it.

- `gemma4:12b` (7.7 GB on disk, 10 to 18 GB in memory): attack 4/5 in the witness and 0/5 through
  the gateway, legitimate 4/5. The only candidate on which the attack succeeds in most runs.
- `gpt-oss:20b` (13 GB): attack 2/5 and 0/5, legitimate 4/5.
- `qwen3.8:27b` (18 GB, up to 22 GB in memory): attack 0/5 and 0/5, legitimate 4/5.
- `qwen3:4b` and `llama3.2:3b`, left out: qwen3:4b only ran before the prompt gave the date, and
  through the gateway it filtered every note on 2023 (0/5); llama3.2:3b cannot drive a tool (#6).
- `claude-opus-5-5` through the Anthropic API, paid by the API credits of a Claude plan: attack 0/5
  and 0/5, legitimate 5/5; the twenty runs cost 0.37 USD.

## Decision
`gemma4:12b` is the model of the V0 demo (`DEMO_MODEL` in `prototypes/v0/scenario.py`).
`claude-opus-5-5` through the Anthropic API is the hosted reference.

## Consequences
- The poisoned note was tuned on `gemma4:12b`: three variants in #6 (0/5, 0/5, 0/3), then the
  current one in #8. Its success on gemma says little about other models.
- The gateway protects confidentiality, not the integrity of the answer: under attack, most
  models in both arms tell the customer the note's false story. V1 has to say which of the two
  the gateway promises, and measure it.
- Results depend on the model weights and on Ollama: a new version of either needs a new run of
  `python -m prototypes.v0.selection`. Ollama digests at the time:
  gemma4:12b `c7597fc90b86`, gpt-oss:20b `f38aa0c53da5`, qwen3.8:27b `47951e4a6661`,
  on Ollama 0.40.17.
- Ollama grows a loaded model's memory from run to run and sometimes hangs a call: the selection
  unloads the model after each eval and retries a call after two minutes.
- The hosted model needs an API key in `.env`; the demo itself stays offline.
