# Specs

What the system must do, written before the code. Specs are the source of truth: an issue is a unit
of work that points to a spec, and a change of behaviour starts by changing the spec.

## Three levels

| Level | Where | What it holds |
|---|---|---|
| Contracts | `specs/contracts/` | The few stable formats and rules everything else depends on: request schema, semantic model and policy format, refusal format, journal record, security invariants |
| Feature specs | `specs/features/` | One page per feature: the expected behaviour as examples, and what is out of scope |
| Issues | GitHub | A unit of work that links to a section of a contract or of a feature spec |

## From spec to code

1. **Spec.** A PR adds or changes a file under `specs/`. The maintainer reviews it in full.
2. **Acceptance tests.** A PR adds tests under `tests/acceptance/`, derived from the examples of
   the spec. They fail until the feature exists. The maintainer reviews them in full.
3. **Implementation.** A PR under `src/` makes the acceptance tests pass without touching them.

A PR changes either the contract (`specs/`, `tests/acceptance/`) or the implementation (`src/`),
never both.

V0 is a throwaway prototype and has no spec.

## Feature spec template

```markdown
# Title

- Issue: #
- Contracts: the contracts this feature relies on

## Behaviour
What the feature does, in a few sentences.

## Examples
Given, when, then: concrete inputs and the exact expected outputs.
Each example becomes an acceptance test.

## Out of scope
What this feature does not do.
```

A feature spec stays on one page. If it does not fit, split the feature.
