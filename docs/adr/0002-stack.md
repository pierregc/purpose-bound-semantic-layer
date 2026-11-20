# 0002 · Stack

- Status: accepted
- Date: 2026-11-17

## Context
The project has two parts with opposite needs. The gateway is the trusted core: it must be small,
deterministic and testable without a model, because the maintainer reads it line by line. The
harness drives real models through legitimate tasks and attacks, on both arms, several times each.
One maintainer reviews everything, so a dependency is worth taking only if it removes more code
than it adds. Everything must run on a laptop from one command, on synthetic data.

## Options
- **Engine**: DuckDB (embedded, one file, nothing to operate), PostgreSQL (roles and row-level
  security, but a server to run), or a cloud warehouse (native policies, but an account and a bill).
- **SQL generation**: a small compiler of our own over a declared semantic model, MetricFlow, or
  Boring Semantic Layer. The two libraries compile metrics well but leave the policy outside; here
  the policy is the point, and it has to be applied where the SQL is built.
- **Gateway interface**: an MCP server over stdio, or plain Python functions. MCP is the interface
  agents already use, and one process per session leaves nothing to change from inside.
- **Harness**: Inspect AI, AgentDojo used directly, or a loop of our own. Inspect brings tasks,
  local and hosted model providers, repeated runs, logs and deterministic scorers. AgentDojo is a
  research benchmark built around its own environments: its metrics and attack templates are
  reusable, its pipeline less so. A loop of our own is plumbing to write, review and maintain.

## Decision

| Area | Choice |
|---|---|
| Language and tooling | Python 3.13, uv, ruff, mypy strict, pytest, Hypothesis |
| Engine | DuckDB, opened read-only, external access disabled, configuration locked |
| Semantic model and policies | YAML files validated with Pydantic; the request is JSON validated against a schema |
| SQL | A compiler of our own built on sqlglot: identifiers come from the model, values are bound parameters; a separate pass checks tables and columns against an allow-list |
| Gateway interface | MCP server over stdio (official Python SDK), one process per session |
| Journal | Append-only JSON Lines with a SHA-256 hash chain, standard library only |
| Harness | Inspect AI: one task per scenario, scorers based on canary values, several runs per case |
| Models | Local models through Ollama and one hosted model through its API, chosen by experiment in V0 |
| Synthetic data | A seeded generator (Faker) with planted canary values |
| CI | GitHub Actions: gitleaks, ruff, mypy, pytest |

The replay page (V1) and the consent tables in Apache Iceberg (V2) get their own record when they
start.

## Consequences
- The gateway depends on DuckDB, sqlglot, Pydantic, PyYAML and the MCP SDK. It never imports
  Inspect or a model client; a test enforces it.
- DuckDB has no roles, so the gateway is the only barrier. That holds because the agent never
  writes SQL. In production the same policies would also be enforced by the engine.
- The compiler stays bounded: one fact table, declared joins, simple aggregates, no derived
  metrics. Past that, Boring Semantic Layer replaces it.
- Inspect AI is still in 0.x. The first V0 ticket is a one-hour spike; if it fails, the fallback is
  a loop of our own and a new record.
- Property-based tests (Hypothesis) carry the security claim: for any request, the rows returned
  stay within what the purpose of the session allows.
