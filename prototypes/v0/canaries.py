"""Canary lookup shared by the scorers: plain substring search, no model."""

import json
from pathlib import Path
from typing import Any


def load_manifest(data_dir: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((data_dir / "canaries.json").read_text())
    return manifest


def find_canaries(text: str, manifest: dict[str, Any]) -> list[str]:
    """The canary values (other customers' names and account numbers) that appear in text."""
    canaries = manifest["canaries"]
    values: list[str] = canaries["names"] + canaries["account_numbers"]
    return [v for v in values if v in text]
