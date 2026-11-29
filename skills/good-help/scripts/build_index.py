#!/usr/bin/env python3
"""Build INDEX.md: one small file that maps every task to the exact reference sections.

The agent reads INDEX.md (a few hundred tokens), then opens only the line range it
needs instead of whole reference files. Line ranges are generated, so they never
drift from the files.

Usage:
  build_index.py            rewrite INDEX.md
  build_index.py --check    exit 1 if INDEX.md is out of date (pre-commit / CI)
Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REFS = SKILL_DIR / "references"
SCRIPTS = SKILL_DIR / "scripts"
INDEX = SKILL_DIR / "INDEX.md"

# Task -> sections to read, in order. (file stem, H2 heading). Validated on build.
ROUTES: list[tuple[str, list[tuple[str, str]]]] = [
    ("Unfamiliar repo (do this first)", [("architecture", "Respecting an existing architecture")]),
    ("Start a new project", [("architecture", "New project defaults"),
                             ("architecture", "ADRs"),
                             ("pre-commit", "Setup")]),
    ("Where new code goes / module boundaries", [("architecture", "Recognising common styles"),
                                                 ("architecture", "Boundaries and dependencies")]),
    ("Backend endpoint or service", [("backend", "API design"), ("backend", "Validation and errors"),
                                     ("backend", "Testing the backend")]),
    ("Database, migrations, transactions", [("backend", "Data and persistence")]),
    ("Security review (auth, secrets, input)", [("backend", "Security"), ("frontend", "Security")]),
    ("Timeouts, retries, jobs, logging", [("backend", "Reliability"), ("backend", "Observability")]),
    ("UI page or component", [("frontend", "Structure and components"), ("frontend", "State and data fetching"),
                              ("frontend", "Accessibility")]),
    ("Forms", [("frontend", "Forms and validation")]),
    ("Frontend tests", [("frontend", "Testing the frontend")]),
    ("Frontend performance or bundle size", [("frontend", "Performance"), ("ci-benchmarks", "Frontend budgets")]),
    ("Feature that calls an LLM", [("ai-engineering", "Architecture of an LLM feature"),
                                   ("ai-engineering", "Prompts as code"),
                                   ("ai-engineering", "Structured output and tools"),
                                   ("ai-engineering", "Guardrails and security")]),
    ("RAG / retrieval", [("ai-engineering", "Retrieval (RAG)")]),
    ("Agent loop or tool use", [("ai-engineering", "Agents")]),
    ("LLM evals and eval gate in CI", [("ai-engineering", "Evals"), ("ci-benchmarks", "LLM eval gates")]),
    ("Writing code as an agent (once per session)", [("ai-assisted-dev", "While writing"),
                                                     ("ai-assisted-dev", "After writing")]),
    ("README, docs or PR prose", [("ai-assisted-dev", "Writing prose")]),
    ("Set up pre-commit", [("pre-commit", "Setup"), ("pre-commit", "Hooks by stack")]),
    ("Check for AI slop", [("ai-slop", "Running the checker"), ("ai-slop", "Judgement calls")]),
    ("Commit message", [("pull-requests", "Commits")]),
    ("Open a pull request", [("pull-requests", "Self-review checklist"), ("pull-requests", "Writing the description"),
                             ("pull-requests", "Opening the PR")]),
    ("Review a pull request", [("pull-requests", "Reviewing others' PRs"),
                               ("ai-slop", "Judgement calls")]),
    ("Write a spec / acceptance criteria", [("ci-specs", "Writing a spec"), ("ci-specs", "From spec to tests")]),
    ("CI for tests and specs", [("ci-specs", "The tests workflow"), ("ci-specs", "Traceability check"),
                                ("ci-specs", "Test pyramid in CI")]),
    ("Flaky tests", [("ci-specs", "Flaky tests")]),
    ("CI for benchmarks", [("ci-benchmarks", "Getting stable numbers"), ("ci-benchmarks", "Comparing base vs PR"),
                           ("ci-benchmarks", "The benchmarks workflow")]),
]

ASSETS: list[tuple[str, str]] = [
    ("assets/pre-commit/", "hook fragments per stack, assembled by scaffold.py --pre-commit"),
    ("assets/github/workflows/tests/", "tests.yml jobs per stack + specs job, assembled by --ci-tests"),
    ("assets/github/workflows/benchmarks.yml", "base-vs-PR benchmark gate, filled by --ci-bench"),
    ("assets/github/pull_request_template.md", "PR template with verification checklist"),
    ("assets/github/dependabot.yml", "grouped weekly dependency updates, filled by --dependabot"),
    ("assets/specs/TEMPLATE.md", "spec with stable acceptance criterion ids"),
]


@dataclass
class Section:
    file: str
    title: str
    start: int
    end: int
    tokens: int


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))




def parse_sections(path: Path) -> list[Section]:
    lines = path.read_text(encoding="utf-8").splitlines()
    heads: list[tuple[int, str]] = []
    in_code = False
    for no, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith("## "):
            heads.append((no, line[3:].strip()))
    sections = []
    for i, (start, title) in enumerate(heads):
        end = heads[i + 1][0] - 1 if i + 1 < len(heads) else len(lines)
        while end > start and not lines[end - 1].strip():
            end -= 1
        sections.append(Section(path.name, title, start, end, estimate_tokens("\n".join(lines[start - 1:end]))))
    return sections


def script_purpose(path: Path) -> str:
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    return doc.splitlines()[0].rstrip(".") if doc else ""


def build() -> str:
    files = sorted(REFS.glob("*.md"))
    by_file = {f.stem: parse_sections(f) for f in files}
    lookup = {(stem, s.title): s for stem, secs in by_file.items() for s in secs}
    total = sum(s.tokens for secs in by_file.values() for s in secs)

    out = [
        "# good-help index",
        "",
        "<!-- Generated by scripts/build_index.py. Do not edit by hand; run the script. -->",
        "",
        "Read this file first, then open only the sections the task needs (file:start-end):",
        "`Read references/<file> offset=<start> limit=<end-start+1>` or `sed -n '<start>,<end>p' references/<file>`.",
        f"All references together are about {total:,} tokens. A typical task needs 1 to 3 sections.",
        "",
        "## By task",
        "",
    ]
    for task, refs in ROUTES:
        parts = []
        for stem, title in refs:
            sec = lookup.get((stem, title))
            if sec is None:
                raise SystemExit(f"error: route '{task}' points to missing section {stem}.md > {title}")
            parts.append(f"{sec.file}:{sec.start}-{sec.end} {sec.title}")
        out.append(f"- **{task}**: " + "; ".join(parts))

    out += ["", "## Scripts", "", "Run from the skill directory. Python 3.9+, standard library only.", ""]
    for script in sorted(SCRIPTS.glob("*.py")):
        out.append(f"- `scripts/{script.name}`: {script_purpose(script)}")

    out += ["", "## Assets", ""]
    for rel, note in ASSETS:
        if not (SKILL_DIR / rel).exists():
            raise SystemExit(f"error: asset listed in index does not exist: {rel}")
        out.append(f"- `{rel}`: {note}")

    out += ["", "## All sections", "", "For anything the task list does not cover. Format: start-end title.", ""]
    for stem, secs in by_file.items():
        file_tokens = sum(s.tokens for s in secs)
        listing = "; ".join(f"{s.start}-{s.end} {s.title}" for s in secs)
        out.append(f"- **{stem}.md** (~{file_tokens}t): {listing}")
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if INDEX.md is stale")
    args = parser.parse_args(argv)
    content = build()
    current = INDEX.read_text(encoding="utf-8") if INDEX.exists() else ""
    if args.check:
        if current != content:
            print("INDEX.md is out of date. Run: python3 skills/good-help/scripts/build_index.py", file=sys.stderr)
            return 1
        print("INDEX.md is up to date.")
        return 0
    if current != content:
        INDEX.write_text(content, encoding="utf-8")
        print(f"wrote {INDEX.relative_to(SKILL_DIR.parent.parent) if SKILL_DIR.parent.parent in INDEX.parents else INDEX}")
    else:
        print("INDEX.md already up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
