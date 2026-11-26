# Architecture Decision Records

One file per significant decision, numbered in order: `NNNN-short-title.md` (e.g. `0001-spec-driven-workflow.md`).
A record keeps its text; its status line follows the decision.
A later decision is a new record linking its predecessor.

## Template

```markdown
# NNNN · Title

- Status: proposed | accepted | superseded by NNNN
- Date: YYYY-MM-DD

## Context
What forces the decision: constraints, requirements, what we know.

## Options
The alternatives considered, with their trade-offs.

## Decision
What we chose, in one or two sentences.

## Consequences
What becomes easier, what becomes harder, what we must watch.
```

## Records

| ADR | Title | Status |
|---|---|---|
| [0001](0001-spec-driven-workflow.md) | Spec-driven workflow on GitHub Issues and Projects | accepted |
| [0002](0002-stack.md) | Stack | accepted |
| [0003](0003-models.md) | Models | accepted |
