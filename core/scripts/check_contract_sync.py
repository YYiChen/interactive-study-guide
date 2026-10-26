#!/usr/bin/env python3
"""Check that the StudyHub contracts copied into this skill match the pinned versions.

Usage:
    python core/scripts/check_contract_sync.py
    python core/scripts/check_contract_sync.py --platform C:/Projects/StudyHub

Exit code 0 = all present files match; 1 = drift or missing platform contract.
The pinned hashes live here and in core/references/platform-delivery.md; bump both
together when the platform contract version changes.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

PINNED = {
    "bridge-v1.md": "b66d650fc0e3dbc54b81d1b5732630ce9ad0f3f5621ccd1ab47e71451ed97c4d",
    "bridge-message.schema.json": "5c715da7f8a6a6c208987704c3afbb582b0ef00bb3a0f1628732b66155e1e702",
    "material-manifest.schema.json": "8dcf5c4fd37acf513dfeb02996cad7060953e6c75254e9f9f1a505fc22e8cd58",
    "note-document.schema.json": "3ce4302be4e34af8a20ea4764288c136b3a628ddd6a1796242582a6460850540",
    "openapi.yaml": "9c8ae5950508be0f9823471e4a31a574843153208542a3a8ea655def3b23316c",
}

SKILL_ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", type=Path, default=None, help="StudyHub repo root (optional)")
    args = parser.parse_args(argv)

    local_schema = SKILL_ROOT / "core/assets/material-manifest.schema.json"
    if not local_schema.is_file():
        print("MISSING core/assets/material-manifest.schema.json", file=sys.stderr)
        return 1
    if digest(local_schema) != PINNED["material-manifest.schema.json"]:
        print("DRIFT  core/assets/material-manifest.schema.json", file=sys.stderr)
        return 1
    print("OK     material-manifest.schema.json")

    if not args.platform:
        print("note   pass --platform <StudyHub> to compare all five contracts")
        return 0

    contracts = args.platform / "contracts"
    failed = False
    for name, want in PINNED.items():
        path = contracts / name
        if not path.is_file():
            print(f"MISSING {name}", file=sys.stderr)
            failed = True
            continue
        got = digest(path)
        if got != want:
            print(f"DRIFT  {name}: {got}", file=sys.stderr)
            failed = True
        else:
            print(f"OK     {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
