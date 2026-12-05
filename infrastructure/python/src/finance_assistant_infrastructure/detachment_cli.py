"""Credential-free command entry point for the App Platform detachment guard."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from json import JSONDecodeError
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError

from finance_assistant_infrastructure.detachment import (
    DestructionExpectation,
    DetachmentRefusal,
    require_current_detachment,
)

MAX_DOCUMENT_BYTES = 262_144


def _load_object(path: Path) -> dict[str, Any]:
    """Load one bounded local JSON object without resolving links or external state."""

    if path.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("document exceeds the detachment guard size limit")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("detachment guard document must be an object")
    return cast(dict[str, Any], value)


def main(arguments: Sequence[str] | None = None) -> int:
    """Validate evidence against an exact expectation and return before any mutation on failure."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--expectation", required=True, type=Path)
    selected = parser.parse_args(arguments)
    try:
        evidence = _load_object(selected.evidence)
        expectation = DestructionExpectation.model_validate(_load_object(selected.expectation))
        require_current_detachment(evidence, expectation, now=datetime.now(UTC))
    except (
        DetachmentRefusal,
        FileNotFoundError,
        JSONDecodeError,
        OSError,
        ValidationError,
        ValueError,
    ) as error:
        print(
            f"detachment evidence refused before mutation: {error}",
            file=sys.stderr,
        )
        return 2
    print("detachment evidence accepted for the exact Finance target set")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
