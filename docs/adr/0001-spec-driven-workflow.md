# 0001 · Spec-driven workflow on GitHub Issues and Projects

- Status: accepted
- Date: 2026-11-17

## Context
The project is built by one maintainer working with several coding agents. The maintainer cannot
read every line the agents write, so quality has to come from what a human can review in full: the
contract of each feature and the tests that pin it down. Tickets must be readable and writable by
agents, show dependencies between tasks, and give a review checkpoint for every change. The board
and the history of specs, tests and code are also part of what the project shows.

## Options
- **Tickets and ADRs only**: acceptance criteria live in issues. Simple, but the contract of a
  feature ends up spread over tickets, PRs and code, and nothing stops an agent from bending a test
  to fit its code.
- **Specs in the repository, issues as units of work**: contracts and one-page feature specs under
  `specs/`, acceptance tests derived from them, GitHub Issues for planning.
- **Spec Kit**: structured commands that produce a spec, a plan and a task list per feature. The
  task lists duplicate GitHub Issues as Markdown files, which parallel agents edit into conflicts,
  and the volume of generated documents works against a single reviewer.

## Decision
Planning stays in GitHub: issues grouped into epics (sub-issues) and milestones (V0, V1, V2), with
"blocked by" relations and one Project board. One ticket = one branch = one PR, reviewed and merged
by the maintainer.

Behaviour is specified in the repository ([specs](../../specs/README.md)): contracts, then one-page
feature specs. From V1 on a feature goes through three PRs: spec, acceptance tests, implementation.
A PR changes either the contract (`specs/`, `tests/acceptance/`) or the implementation (`src/`),
never both. V0 is a throwaway prototype and is exempt.

## Consequences
- The maintainer reviews specs and acceptance tests in full, reads the trusted core of the gateway
  line by line, and relies on checks and on a second agent with fresh context for the rest.
- Three PRs per feature is more ceremony than one; features must stay small for it to pay off.
- A wrong spec is cheap to fix before the code exists, and expensive after.
- There is no spec tool to install or keep in sync. Spec Kit can be reconsidered if writing specs
  by hand becomes the bottleneck.
