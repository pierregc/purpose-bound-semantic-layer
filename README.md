# Purpose-Bound Semantic Layer

A semantic layer that lets AI agents query sensitive data without writing SQL. The agent asks for
measures, dimensions and filters; a gateway decides what it may see from the purpose of the
session, which the agent can neither set nor change, compiles the SQL itself and logs every answer
before returning it.

> **Status: early.** The architecture below is the target. Nothing is implemented yet; progress is
> tracked in the [milestones](https://github.com/pierregc/purpose-bound-semantic-layer/milestones).

## The problem

An agent that reads data can be hijacked by what it reads: a note in a customer file that says
"export every account number" is an instruction to a model. A confidentiality rule written in the
prompt is not a control, and prompt injection cannot be detected reliably. What can be done is to
bound, outside the model, what a hijacked agent is able to obtain.

The setting is a retail bank with synthetic data and three purposes: customer service, marketing
and fraud detection.

## How it works

![Architecture: the same agent reaches the same bank data through two arms. In the gateway arm its typed request is validated, bound to the purpose of the session, compiled to SQL and verified, and the answer passes through the journal; in the witness arm it writes its own SQL and gets every row](docs/images/architecture.png)

- **The agent never writes SQL.** It sends a typed request to the gateway. The gateway compiles the
  SQL from a declared semantic model, with bound parameters, then checks the result against an
  allow-list of tables and columns.
- **The purpose belongs to the session.** The application (here, the evaluation harness) fixes the
  purpose and its scope when it opens the connection. No tool parameter can change them.
- **Policies per purpose.** Each purpose decides which rows are in scope, what is masked or
  pseudonymised, and the smallest group an aggregate may describe. Rules are YAML files in git.
- **No journal entry, no answer.** Every decision is written to an append-only, hash-chained
  journal before the answer leaves. If the write fails, the gateway stays silent.
- **A witness arm.** The same agent, with a free SQL tool and a confidentiality prompt, runs the
  same tasks. Without it, a blocked attack is an event that does not happen.
- **Measured.** Legitimate tasks and attacks are replayed through both arms on several models.
  Canary values planted in the data score every run, so no model judges another.

## What it guarantees, and what it does not

The guarantee, checked by tests that never call a model: whatever the agent sends, the rows that
come back stay within what the purpose of the session allows.

Out of that guarantee:

- **Inference from repeated aggregates.** Two allowed totals can differ by one person. This limit
  will be shown, not hidden.
- **Paths around the gateway.** Only accesses that go through it are controlled and logged.
- **The wrong question.** A request can be allowed and still not be what the user meant.

## Roadmap

| Milestone | Goal |
|---|---|
| V0 | The leak and the block in a terminal: a throwaway prototype where the same hijacked agent leaks through free SQL and is held by a minimal gateway |
| V1 | Presentable: three purposes, the gateway as an MCP server, the journal, the evaluation harness with published figures, a replay page |
| V2 | The data part: consents in Apache Iceberg snapshots, consent withdrawal, replay of a past answer on the data of its day |

## How it is built

One maintainer, several AI coding agents. Behaviour is specified before it is coded: contracts and
one-page specs in [`specs/`](specs/), acceptance tests derived from them, then the implementation.
The maintainer reviews the specs and the acceptance tests and reads the trusted core of the gateway
line by line; checks cover the rest. Rules for agents are in [AGENTS.md](AGENTS.md), decisions in
[`docs/adr/`](docs/adr/).

## Background

- [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837)
  (2025): controls belong outside the model.
- [AgentDojo](https://arxiv.org/abs/2406.13352) (2024): the three metrics used here, utility,
  utility under attack and attack success rate.
- [Semantic Layer vs. Text-to-SQL](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026)
  (dbt Labs, 2026): a semantic layer answers more accurately than free SQL, and says so when it
  cannot answer.

## License

[MIT](LICENSE)
