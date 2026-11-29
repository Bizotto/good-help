#!/usr/bin/env python3
"""Check that every acceptance criterion in the specs is referenced by a test.

Criterion ids look like AC-ORDERS-001 (uppercase, dash-separated). Tests may
reference them as AC-ORDERS-001 or AC_ORDERS_001 (Go/Rust test names), in
names, tags (@AC-ORDERS-001), markers or comments.

Usage:
  spec_coverage.py --specs specs --tests tests src [--id-prefix AC] [--format json]

Exit codes: 0 all covered, 1 criteria without tests, 2 bad input.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SPEC_EXTS = {".md", ".mdx", ".feature", ".txt", ".rst", ".yaml", ".yml"}
TEST_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target", "vendor"}
BINARY_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz", ".woff", ".woff2", ".lock"}


def id_regex(prefix: str) -> re.Pattern:
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(prefix)}[-_][A-Z0-9]+(?:[-_][A-Z0-9]+)*")


def normalise(token: str) -> str:
    return token.replace("_", "-")


def iter_files(roots: list[Path], exts: set[str] | None = None):
    for root in roots:
        if root.is_file():
            yield root
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or any(part in TEST_SKIP_DIRS for part in path.parts):
                continue
            if exts is not None and path.suffix.lower() not in exts:
                continue
            if path.suffix.lower() in BINARY_EXTS:
                continue
            yield path


def collect_spec_ids(spec_roots: list[Path], pattern: re.Pattern) -> dict[str, str]:
    ids: dict[str, str] = {}
    for path in iter_files(spec_roots, SPEC_EXTS):
        if path.name.upper().startswith("TEMPLATE") or path.name.startswith("_"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in pattern.findall(text):
            ids.setdefault(normalise(token), path.as_posix())
    return ids


def collect_test_refs(
    test_roots: list[Path], pattern: re.Pattern, exclude: list[Path] | None = None
) -> dict[str, set[str]]:
    refs: dict[str, set[str]] = {}
    excluded = [e.resolve() for e in exclude or []]
    for path in iter_files(test_roots):
        resolved = path.resolve()
        if any(resolved == e or e in resolved.parents for e in excluded):
            continue  # spec files mention every id; they are not tests
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in pattern.findall(text):
            refs.setdefault(normalise(token), set()).add(path.as_posix())
    return refs


def match(spec_ids: dict[str, str], refs: dict[str, set[str]]):
    covered: dict[str, set[str]] = {sid: set() for sid in spec_ids}
    unknown: dict[str, set[str]] = {}
    for token, files in refs.items():
        # Prefix match: Go-style names such as TestX_AC_ORDERS_001_Rejects yield the
        # token AC-ORDERS-001-R, which must still count for AC-ORDERS-001.
        hits = [sid for sid in spec_ids if token == sid or token.startswith(sid + "-")]
        if hits:
            for sid in hits:
                covered[sid] |= files
        else:
            unknown[token] = files
    missing = sorted(sid for sid, files in covered.items() if not files)
    return covered, missing, unknown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check acceptance criteria are covered by tests.")
    parser.add_argument("--specs", nargs="+", type=Path, default=[Path("specs")])
    parser.add_argument("--tests", nargs="+", type=Path, default=[Path("tests")])
    parser.add_argument("--id-prefix", default="AC", help="criterion id prefix (default: AC)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--warn-only", action="store_true", help="report but always exit 0")
    args = parser.parse_args(argv)

    spec_roots = [p for p in args.specs if p.exists()]
    if not spec_roots:
        print(f"no spec folder found ({', '.join(map(str, args.specs))}); nothing to check.")
        return 0
    test_roots = [p for p in args.tests if p.exists()]

    pattern = id_regex(args.id_prefix)
    spec_ids = collect_spec_ids(spec_roots, pattern)
    refs = collect_test_refs(test_roots, pattern, exclude=spec_roots)
    covered, missing, unknown = match(spec_ids, refs)

    if args.format == "json":
        print(
            json.dumps(
                {
                    "criteria": len(spec_ids),
                    "covered": {k: sorted(v) for k, v in covered.items() if v},
                    "missing": [{"id": m, "spec": spec_ids[m]} for m in missing],
                    "unknown_refs": {k: sorted(v) for k, v in unknown.items()},
                },
                indent=2,
            )
        )
    else:
        done = len(spec_ids) - len(missing)
        print(f"spec coverage: {done}/{len(spec_ids)} acceptance criteria referenced by tests")
        for sid in missing:
            print(f"  MISSING  {sid}  ({spec_ids[sid]})")
        for token, files in sorted(unknown.items()):
            print(f"  UNKNOWN  {token}  referenced in {', '.join(sorted(files))} but not in any spec")
        if missing:
            print("Add a test that names each missing id (test name, tag, marker or comment).")

    return 1 if missing and not args.warn_only else 0


if __name__ == "__main__":
    sys.exit(main())
