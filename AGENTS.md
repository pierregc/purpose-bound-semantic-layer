# AGENTS.md

Instructions for coding agents working on this repository.
Read this file before starting any ticket.

## Project

Purpose-Bound Semantic Layer lets AI agents query sensitive data without writing SQL. The agent
sends a typed request (measures, dimensions, filters) to a gateway; the gateway decides what the
agent may see from the purpose of the session, which the agent cannot set, compiles the SQL itself
and logs every answer before returning it. A witness arm (the same agent with free SQL) and an
evaluation harness measure what the gateway changes.

Two parts with opposite rules:

- **The gateway** is deterministic and never calls a model. It is the trusted core: small, plain,
  read line by line by the maintainer.
- **The harness** is the only place that talks to a model. It replays legitimate tasks and attacks
  through both arms and scores them without a model.

Work is planned in GitHub Issues, grouped into epics and milestones (V0, V1, V2), with "blocked by"
relations between tickets. Decisions are recorded as ADRs in `docs/adr/`. Behaviour is specified in
`specs/` before it is coded ([ADR 0001](docs/adr/0001-spec-driven-workflow.md)).

## Stack

| Area | Tools |
|---|---|
| Gateway | Python 3.13, DuckDB, sqlglot, Pydantic, MCP server over stdio |
| Harness | Inspect AI, local models through Ollama, one hosted model |
| Tooling | uv, ruff, mypy strict, pytest, Hypothesis, GitHub Actions |

The reasons are in [ADR 0002](docs/adr/0002-stack.md). A dependency arrives with the first ticket
that needs it.

## Repository layout

| Path | Content |
|---|---|
| `specs/` | Contracts and feature specs: the source of truth |
| `src/pbsl/` | The gateway |
| `tests/unit/` | Unit tests of the gateway |
| `tests/acceptance/` | Acceptance tests derived from the specs |
| `evals/` | The harness: tasks, attacks, scorers |
| `prototypes/` | Throwaway prototypes (V0) |
| `scripts/` | Scripts used by the checks |
| `docs/` | Documentation; `docs/adr/` holds architecture decision records |

A folder is created by the first ticket that needs it.

## Commands

uv installs Python 3.13 itself. Run from the repository root:

```sh
uv sync
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
make check    # everything CI runs
```

Before opening a PR, `make check` must pass.

## Workflow

- Read the ticket and its blockers with `gh issue view <n>` before starting.
- **One ticket = one branch = one PR.** Never push to `main`.
- Open the PR as a draft while iterating and mark it ready for review once the checks pass. Only ready PRs run `ci`.
- Branch name: `<type>/<issue-number>-<short-slug>`, e.g. `feat/12-request-schema`.
- Commit messages are one simple, clear line following [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`). No body.
- The PR description starts with `Closes #<issue>` and lists how each acceptance criterion was verified. A change of behaviour includes the terminal output or the results table that shows it.
- **Stay in scope.** Do only what the ticket describes. If you find something else worth doing, mention it in the PR description instead of doing it.
- If the ticket is ambiguous or an acceptance criterion cannot be met, say so in the PR (or stop and ask) rather than guessing silently.
- A choice that affects other tickets (a format, a library, an architecture pattern) needs an ADR in `docs/adr/`, following `docs/adr/README.md`.

## Spec first

From V1 on, a feature goes through three PRs, in this order ([specs](specs/README.md)):

1. **Spec**: a contract in `specs/contracts/` or a one-page spec in `specs/features/`.
2. **Acceptance tests** in `tests/acceptance/`, derived from the examples of the spec, failing.
3. **Implementation** in `src/` that makes them pass without touching them.

- A PR changes either the contract (`specs/`, `tests/acceptance/`) or the implementation (`src/`), never both. The `contract` job of `ci` fails otherwise.
- A change of behaviour starts by changing the spec, never the code.
- Unit tests come with the code they test, in `tests/unit/`.
- V0 is a throwaway prototype under `prototypes/`: no spec, no acceptance tests.

## Gateway rules

- The gateway never imports a model client or the harness.
- SQL is built from the semantic model. Identifiers are looked up in the model, never taken from the request; values are bound parameters, never concatenated.
- The session (purpose, scope) is fixed when the connection opens. No tool parameter can set or change it.
- No journal entry, no answer.
- Keep the trusted core (request validation, policies, compiler, verifier, journal) small and plain. No clever abstraction.

## Conventions

- English everywhere: code, comments, docs, commit messages, issues, PRs.
- Code should speak for itself. Comments are rare and short: what a function is for, or a one-line hint when something is not obvious. No blocks of context; less is better than too much.
- No attribution lines: no co-author trailers in commits, no generated-by footers in PRs or issues.
- All data is synthetic. Never commit real personal data, secrets, API keys or `.env` files.

## Parallel work

Several agents work on the repository at the same time, each on its own branch.

- Work in a separate git worktree per ticket.
- Touch only the files your ticket needs.
- `uv.lock`: never resolve conflicts by hand. Rebase on `main`, take `main`'s lockfile, then re-run `uv lock` to add your changes back.
- Rebase on `main` before asking for a review if `main` has moved.
