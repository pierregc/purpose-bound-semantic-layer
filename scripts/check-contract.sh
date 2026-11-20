#!/usr/bin/env bash
# Fails when a branch changes both the contract and the implementation.
set -euo pipefail

base="${1:-origin/main}"
files=$(git diff --name-only "$base"...HEAD)

contract=$(grep -E '^(specs/|tests/acceptance/)' <<< "$files" || true)
code=$(grep -E '^src/' <<< "$files" || true)

if [[ -n "$contract" && -n "$code" ]]; then
  echo "This branch changes both the contract and the implementation:" >&2
  printf '%s\n' "$contract" "$code" | sed 's/^/  /' >&2
  exit 1
fi
