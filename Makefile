# Local equivalents of the CI checks. `make` lists the targets.
SHELL := /bin/bash
.DEFAULT_GOAL := help
BASE ?= origin/main

.PHONY: help check contract secrets

help:
	@awk -F':.*## ' '/^[a-z-]+:.*## /{printf "  make %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

check: contract ## contract, ruff, format, mypy, pytest: what CI runs
	uv sync --frozen && uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
contract: ## a branch changes the contract or the implementation, not both
	scripts/check-contract.sh $(BASE)
secrets: ## gitleaks on the full history (brew install gitleaks)
	gitleaks git --redact --no-banner
