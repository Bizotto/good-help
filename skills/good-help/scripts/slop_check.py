#!/usr/bin/env python3
"""Flag common AI-slop patterns in changed lines or files.

Modes:
  slop_check.py --staged             added lines in the git index (pre-commit)
  slop_check.py --base origin/main   added lines on this branch vs a base ref
  slop_check.py PATH [PATH ...]      every line of the given files/folders

Exit codes: 0 clean, 1 findings at the failing severity, 2 usage/git error.
Silence one line with a comment containing "slop-ok" plus a reason.
Standard library only; Python 3.10+.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

SEVERITY_ORDER = {"info": 0, "warning": 1, "error": 2}

PROSE_EXTS = {".md", ".mdx", ".rst", ".txt", ".adoc"}
HASH_COMMENT_EXTS = {
    ".py",
    ".rb",
    ".sh",
    ".bash",
    ".zsh",
    ".yml",
    ".yaml",
    ".toml",
    ".r",
    ".pl",
    ".ex",
    ".exs",
    ".tf",
    ".cfg",
    ".ini",
    ".dockerfile",
    ".mk",
    ".cmake",
    ".nix",
}
SLASH_COMMENT_EXTS = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".cs",
    ".swift",
    ".scala",
    ".dart",
    ".php",
    ".vue",
    ".svelte",
    ".css",
    ".scss",
    ".less",
    ".proto",
    ".groovy",
    ".gradle",
}
SQL_COMMENT_EXTS = {".sql", ".lua", ".hs", ".elm"}
JS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
CODE_EXTS = HASH_COMMENT_EXTS | SLASH_COMMENT_EXTS | SQL_COMMENT_EXTS | {".html", ".xml"}
FILENAME_EXTS = {"Dockerfile": ".dockerfile", "Makefile": ".mk", "Containerfile": ".dockerfile"}

DEFAULT_EXCLUDES = [
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "go.sum",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.svg",
    "*.snap",
    "*.ipynb",
    "node_modules/*",
    "vendor/*",
    "dist/*",
    "build/*",
    ".git/*",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.ico",
    "*.pdf",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.zip",
    "*.gz",
]

EMOJI = "[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f000-\U0001f2ff⭐✅❌]"


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    pattern: re.Pattern
    message: str
    fix: str
    # "line": whole line, any file kind. "code": whole line in code files.
    # "comment": comment text in code files and every line of prose files.
    scope: str = "line"
    exts: frozenset = field(default_factory=frozenset)  # empty = all
    skip_exts: frozenset = field(default_factory=frozenset)


def _r(pattern: str, flags: int = re.IGNORECASE) -> re.Pattern:
    return re.compile(pattern, flags)


BUZZWORDS = (
    r"seamless(ly)?|robust|leverag(e|es|ing)|delv(e|es|ing)|cutting[- ]edge|game[- ]?changer|"
    r"state[- ]of[- ]the[- ]art|comprehensive|elevate|unlock the (full )?(power|potential)|"
    r"empower(s|ing)?|streamlin(e|es|ed|ing)|supercharge|revolutioni[sz]e|best[- ]in[- ]class|"
    r"world[- ]class|harness the power|in today's (fast[- ]paced|digital)|tapestry|"
    r"it'?s (important|worth) (to note|noting)"
)

RULES: list[Rule] = [
    Rule(
        "merge-marker", "error", _r(r"^(<{7}|>{7})( |$)", 0), "unresolved merge conflict marker", "resolve the conflict"
    ),
    Rule(
        "merge-marker",
        "error",
        _r(r"^={7}$", 0),
        "unresolved merge conflict marker",
        "resolve the conflict",
        skip_exts=frozenset(PROSE_EXTS),
    ),
    Rule(
        "secret",
        "error",
        _r(
            r"-----BEGIN ((RSA|EC|DSA|OPENSSH|PGP) )?PRIVATE KEY( BLOCK)?-----|"
            r"\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b|"
            r"\bsk-ant-[A-Za-z0-9_\-]{20,}|\bsk-(proj-)?[A-Za-z0-9]{32,}\b|"
            r"\bxox[abprs]-[A-Za-z0-9-]{10,}|\bAIza[0-9A-Za-z_\-]{35}\b",
            0,
        ),
        "looks like a secret or private key",
        "remove it, rotate the credential, load it from the environment",
    ),
    Rule(
        "placeholder",
        "error",
        _r(
            r"\bTODO:?\s*(implement|add (the )?(logic|implementation)|fill in)|your (code|logic|implementation) here|"
            r"\brest of (the )?(code|implementation|file|function)\b|\.\.\.\s*(existing|other|remaining|previous) code|"
            r"(existing|remaining|other) code (remains|stays) (the same|unchanged)|\bimplementation goes here\b|"
            r"\badd (more|your|additional) (logic|code|cases) (here|as needed)\b"
        ),
        "placeholder left in finished code",
        "finish the implementation or state the gap in the PR",
        scope="comment",
    ),
    Rule(
        "not-implemented",
        "warning",
        _r(
            r"raise NotImplementedError|throw new Error\(\s*['\"`]not implemented|\bunimplemented!\(|\btodo!\(|"
            r"panic\(\s*\"not implemented"
        ),
        "not-implemented stub",
        "implement it, or mark the method abstract (slop-ok if intentional)",
        scope="code",
    ),
    Rule(
        "conversation-leak",
        "error",
        _r(
            r"\bhere('s| is) (the|your) (updated|complete|full|modified|revised|corrected|final)\b|"
            r"\bI hope this helps\b|\bas an AI\b|\bas a (large )?language model\b|^\W*(certainly|absolutely|sure)[!,]\s|"
            r"\blet me know if you\b|\bI'?ve (updated|added|modified|refactored|fixed) (the|your)\b|"
            r"\bgreat question\b|\byou'?re absolutely right\b"
        ),
        "text addressed to a chat user leaked into the code",
        "delete it",
        scope="comment",
    ),
    Rule(
        "swallowed-exception",
        "warning",
        _r(r"^\s*except(\s+(Exception|BaseException))?(\s+as\s+\w+)?\s*:\s*(pass|\.\.\.)\s*(#.*)?$"),
        "exception swallowed silently",
        "handle it, log it with context, or let it propagate",
        scope="code",
        exts=frozenset({".py"}),
    ),
    Rule(
        "swallowed-exception",
        "warning",
        _r(r"catch\s*(\([^)]*\))?\s*\{\s*\}|\.catch\(\s*\(\s*\w*\s*\)\s*=>\s*(\{\s*\}|null|undefined)\s*\)"),
        "exception swallowed silently",
        "handle it, log it with context, or let it propagate",
        scope="code",
        exts=frozenset(JS_EXTS | {".java", ".kt", ".cs", ".php", ".dart", ".swift"}),
    ),
    Rule(
        "debug-leftover",
        "warning",
        _r(r"\bconsole\.(log|debug|trace)\(|^\s*debugger;?\s*$", 0),
        "debug output left in",
        "remove it or use the project logger",
        scope="code",
        exts=frozenset(JS_EXTS),
    ),
    Rule(
        "debug-leftover",
        "warning",
        _r(
            r"^\s*breakpoint\(\)|\bpdb\.set_trace\(|^\s*import i?pdb\b|"
            r"^\s*print\(\s*f?['\"](debug|here|>>>|-{3,}|xxx)|^\s*print\(\s*f['\"][^'\"]*\{[^}]+=\}",
            re.IGNORECASE,
        ),
        "debug output left in",
        "remove it or use the logging module",
        scope="code",
        exts=frozenset({".py"}),
    ),
    Rule(
        "debug-leftover",
        "warning",
        _r(
            r"\bdbg!\(|fmt\.Print(ln|f)?\(\s*\"(debug|here)|\bSystem\.out\.println\(\s*\"(debug|here)|\bvar_dump\(|\bdd\("
        ),
        "debug output left in",
        "remove it or use the project logger",
        scope="code",
    ),
    Rule(
        "ts-escape-hatch",
        "warning",
        _r(
            r"\bas any\b|:\s*any\b(?!\w)|@ts-ignore|@ts-nocheck|eslint-disable(-next-line|-line)?(?![^\n]*--)\s*([\w@/-]+)?\s*(\*/)?\s*$",
            0,
        ),
        "type or lint escape hatch without a reason",
        "fix the type; or use @ts-expect-error / eslint-disable with '-- reason'",
        scope="line",
        exts=frozenset(JS_EXTS),
    ),
    Rule(
        "ts-escape-hatch",
        "warning",
        _r(r"#\s*type:\s*ignore(?!\[)|#\s*noqa\s*$|#\s*pyright:\s*ignore(?!\[)", 0),
        "blanket type/lint suppression",
        "suppress the specific code, e.g. '# type: ignore[attr-defined]'",
        scope="line",
        exts=frozenset({".py"}),
    ),
    Rule(
        "narration-comment",
        "warning",
        _r(
            r"^\s*(step \d+\s*[:.)-]|now,? (we|let'?s|I)\b|first,? (we|let'?s|I)\b|next,? (we|let'?s|I)\b|"
            r"then,? (we|let'?s)\b|finally,? (we|let'?s|I)\b|let'?s\b|here we\b|we (now|then) (need to|have to|will)\b)"
        ),
        "comment narrates steps instead of explaining why",
        "delete it, or rewrite it as the reason behind the code",
        scope="comment",
        skip_exts=frozenset(PROSE_EXTS),
    ),
    Rule(
        "obvious-comment",
        "info",
        _r(
            r"^\s*((increment|decrement)s? (the )?(counter|count|index|i|j)\b|return(s)? (the )?(result|value)\s*\.?$|"
            r"import (the )?(necessary|required|needed) (modules|libraries|packages|dependencies)|"
            r"(define|create|declare) (a |the )?(new )?(function|class|variable|constant)s?\b|"
            r"initiali[sz]e (the )?variables?\b|loop (through|over) (the |each |all )|call (the )?function\b|"
            r"end of (the )?(function|class|loop|file)\b|constructor\s*$|getter\s*$|setter\s*$)"
        ),
        "comment restates the code",
        "delete it",
        scope="comment",
        skip_exts=frozenset(PROSE_EXTS),
    ),
    Rule(
        "buzzword",
        "info",
        _r(rf"\b({BUZZWORDS})\b"),
        "filler buzzword",
        "say the concrete thing instead",
        scope="comment",
    ),
    Rule(
        "emoji-heading",
        "info",
        _r(rf"^\s*#{{1,6}}\s.*{EMOJI}", 0),
        "emoji in a heading",
        "remove it unless it is the project style",
        scope="line",
        exts=frozenset({".md", ".mdx"}),
    ),
    Rule(
        "emoji-heading",
        "info",
        _r(EMOJI, 0),
        "emoji in a code comment",
        "remove it unless it is the project style",
        scope="comment",
        skip_exts=frozenset(PROSE_EXTS),
    ),
]

COMMENTED_CODE = _r(
    r"^(import |from \S+ import |def |class |return\b|if .*:$|for .*:$|while .*:$|"
    r"(const|let|var|function|export|async) |[\w.\[\]]+\s*=\s*[^=]|[\w.]+\(.*\);?$|\}\s*$|.*;\s*$|.*\{\s*$)",
    0,
)


@dataclass
class Finding:
    path: str
    line: int
    rule: str
    severity: str
    message: str
    fix: str
    text: str


def file_ext(path: str) -> str:
    name = os.path.basename(path)
    if name in FILENAME_EXTS:
        return FILENAME_EXTS[name]
    return os.path.splitext(name)[1].lower()


def comment_text(line: str, ext: str) -> str | None:
    """Return the comment portion of a code line, or None if it has none."""
    stripped = line.strip()
    if ext in PROSE_EXTS:
        return stripped
    markers: list[str] = []
    if ext in HASH_COMMENT_EXTS:
        markers.append("#")
    if ext in SLASH_COMMENT_EXTS:
        markers += ["//", "/*", "*"]
    if ext in SQL_COMMENT_EXTS:
        markers.append("--")
    if ext in {".html", ".xml", ".vue", ".svelte", ".md"}:
        markers.append("<!--")
    for marker in markers:
        if stripped.startswith(marker):
            if marker == "*" and stripped.startswith("*/"):
                return None
            body = stripped[len(marker) :]
            if marker == "#" and body.startswith("!"):  # shebang
                return None
            body = body.strip()
            for closer in ("*/", "-->"):
                if body.endswith(closer):
                    body = body[: -len(closer)]
            return body.strip()
    # Trailing comment: marker preceded by whitespace and outside quotes.
    for marker in [m for m in markers if m in ("#", "//", "--")]:
        for match in re.finditer(r"\s" + re.escape(marker) + r"\s", line):
            before = line[: match.start()]
            if before.count('"') % 2 == 0 and before.count("'") % 2 == 0 and before.count("`") % 2 == 0:
                return line[match.end() :].strip()
    return None


def _is_full_comment(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith(("#", "//", "--", "<!--")) and not stripped.startswith("#!")


def check_line(path: str, lineno: int, line: str, rules: list[Rule]) -> list[Finding]:
    if "slop-ok" in line:
        return []
    ext = file_ext(path)
    is_prose = ext in PROSE_EXTS
    is_code = ext in CODE_EXTS
    comment = comment_text(line, ext) if (is_code or is_prose) else None
    findings = []
    seen = set()
    for rule in rules:
        if rule.exts and ext not in rule.exts:
            continue
        if ext in rule.skip_exts:
            continue
        if rule.scope == "line":
            target = line
        elif rule.scope == "code":
            if not is_code or _is_full_comment(line):
                continue
            target = line
        else:  # comment
            if comment is None:
                continue
            target = comment
        if rule.id in seen:
            continue
        if rule.pattern.search(target):
            seen.add(rule.id)
            findings.append(Finding(path, lineno, rule.id, rule.severity, rule.message, rule.fix, line.strip()[:160]))
    return findings


MULTILINE_RULES = {"swallowed-exception", "commented-out-code"}


def check_block(
    path: str, lines: list[tuple[int, str]], rules: list[Rule], enabled: set[str] | None = None
) -> list[Finding]:
    """Check lines of one file, including the multi-line rules."""
    if enabled is None:
        enabled = {r.id for r in rules} | MULTILINE_RULES
    findings: list[Finding] = []
    for lineno, text in lines:
        findings.extend(check_line(path, lineno, text, rules))

    ext = file_ext(path)
    by_no = dict(lines)

    if "swallowed-exception" in enabled and ext == ".py":
        for lineno, text in lines:
            if re.match(r"^\s*except(\s+(Exception|BaseException))?(\s+as\s+\w+)?\s*:\s*(#.*)?$", text):
                nxt = by_no.get(lineno + 1, "")
                if re.match(r"^\s*(pass|\.\.\.)\s*(#.*)?$", nxt) and "slop-ok" not in text + nxt:
                    findings.append(
                        Finding(
                            path,
                            lineno,
                            "swallowed-exception",
                            "warning",
                            "exception swallowed silently",
                            "handle it, log it with context, or let it propagate",
                            text.strip(),
                        )
                    )

    if "commented-out-code" in enabled and ext in CODE_EXTS:
        run: list[int] = []

        def flush():
            if len(run) >= 3:
                findings.append(
                    Finding(
                        path,
                        run[0],
                        "commented-out-code",
                        "info",
                        f"{len(run)} lines of commented-out code",
                        "delete it; git history keeps it",
                        by_no[run[0]].strip(),
                    )
                )

        prev = None
        for lineno, text in lines:
            body = comment_text(text, ext) if text.strip().startswith(("#", "//")) else None
            looks_code = body is not None and "slop-ok" not in text and bool(COMMENTED_CODE.match(body))
            if looks_code and (prev is None or lineno == prev + 1) and run:
                run.append(lineno)
            elif looks_code:
                flush()
                run = [lineno]
            else:
                flush()
                run = []
            prev = lineno
        flush()
    return findings


# --- input collection ------------------------------------------------------


def git(args: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def parse_diff(diff: str) -> dict[str, list[tuple[int, str]]]:
    """Map file path -> [(new_line_number, text)] for added lines in a unified diff."""
    added: dict[str, list[tuple[int, str]]] = {}
    current: str | None = None
    new_line = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            current = None if target == "/dev/null" else re.sub(r"^b/", "", target)
            continue
        if raw.startswith("@@"):
            match = re.search(r"\+(\d+)(?:,(\d+))?", raw)
            new_line = int(match.group(1)) if match else 0
            continue
        if current is None or raw.startswith(("--- ", "diff --git", "index ", "\\ No newline")):
            continue
        if raw.startswith("+"):
            added.setdefault(current, []).append((new_line, raw[1:]))
            new_line += 1
        elif raw.startswith(" "):
            new_line += 1
    return added


def iter_paths(paths: Iterable[str]) -> Iterator[Path]:
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and not any(
                    part in {".git", "node_modules", ".venv", "venv", "__pycache__"} for part in child.parts
                ):
                    yield child
        elif path.is_file():
            yield path


def read_lines(path: Path) -> list[tuple[int, str]] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    text = data.decode("utf-8", errors="replace")
    return list(enumerate(text.splitlines(), start=1))


def load_excludes(root: Path, extra: list[str]) -> list[str]:
    patterns = list(DEFAULT_EXCLUDES) + extra
    ignore_file = root / ".slopignore"
    if ignore_file.exists():
        for line in ignore_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.append(line.rstrip("/") + ("/*" if line.endswith("/") else ""))
    return patterns


def excluded(path: str, patterns: list[str]) -> bool:
    norm = path.replace(os.sep, "/").lstrip("./")
    name = os.path.basename(norm)
    for pat in patterns:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(name, pat):
            return True
        if pat.endswith("/*") and (norm.startswith(pat[:-1]) or f"/{pat[:-1]}" in f"/{norm}"):
            return True
    return False


# --- output ----------------------------------------------------------------


def render_text(findings: list[Finding], fail_level: str) -> str:
    if not findings:
        return "good-help slop check: no findings."
    out = []
    for f in findings:
        out.append(f"{f.path}:{f.line}: {f.severity} [{f.rule}] {f.message}")
        out.append(f"    > {f.text}")
        out.append(f"    fix: {f.fix}")
    counts = {s: sum(1 for f in findings if f.severity == s) for s in ("error", "warning", "info")}
    out.append("")
    out.append(
        f"good-help slop check: {counts['error']} error(s), {counts['warning']} warning(s), "
        f"{counts['info']} info. Failing at: {fail_level}."
    )
    out.append("Silence a deliberate case with a 'slop-ok: <reason>' comment on that line.")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Flag common AI-slop patterns.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="check added lines in the git index")
    mode.add_argument("--base", metavar="REF", help="check added lines on this branch since merge-base with REF")
    parser.add_argument("paths", nargs="*", help="files or folders to scan fully")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--fail-on", choices=("error", "warning", "info"), help="lowest severity that fails")
    parser.add_argument(
        "--min-severity", choices=("error", "warning", "info"), default="info", help="lowest severity to report"
    )
    parser.add_argument(
        "--disable", default=os.environ.get("GOOD_HELP_SLOP_DISABLE", ""), help="comma-separated rule ids to skip"
    )
    parser.add_argument("--exclude", action="append", default=[], help="glob to skip (repeatable)")
    parser.add_argument("--list-rules", action="store_true", help="print rule ids and exit")
    args = parser.parse_args(argv)

    disabled = {r.strip() for r in args.disable.split(",") if r.strip()}
    rules = [r for r in RULES if r.id not in disabled]
    enabled = ({r.id for r in rules} | MULTILINE_RULES) - disabled

    if args.list_rules:
        for rid in sorted({r.id for r in RULES} | {"commented-out-code"}):
            sev = next((r.severity for r in RULES if r.id == rid), "info")
            print(f"{rid:22} {sev}")
        return 0

    fail_level = args.fail_on or ("warning" if args.strict else "error")

    try:
        root = Path(git(["rev-parse", "--show-toplevel"]).strip()) if (args.staged or args.base) else Path.cwd()
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    patterns = load_excludes(root, args.exclude)

    blocks: dict[str, list[tuple[int, str]]] = {}
    try:
        if args.staged:
            blocks = parse_diff(
                git(["diff", "--cached", "--no-color", "--no-ext-diff", "-U0", "--diff-filter=ACMR"], root)
            )
        elif args.base:
            base = git(["merge-base", args.base, "HEAD"], root).strip()
            blocks = parse_diff(git(["diff", "--no-color", "--no-ext-diff", "-U0", "--diff-filter=ACMR", base], root))
        else:
            if not args.paths:
                parser.error("give paths, --staged or --base REF")
            for path in iter_paths(args.paths):
                lines = read_lines(path)
                if lines is not None:
                    blocks[path.as_posix()] = lines
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    for path, lines in sorted(blocks.items()):
        if excluded(path, patterns):
            continue
        findings.extend(check_block(path, lines, rules, enabled))

    min_sev = SEVERITY_ORDER[args.min_severity]
    findings = [f for f in findings if SEVERITY_ORDER[f.severity] >= min_sev]
    findings.sort(key=lambda f: (-SEVERITY_ORDER[f.severity], f.path, f.line))

    if args.format == "json":
        print(json.dumps({"findings": [asdict(f) for f in findings], "fail_on": fail_level}, indent=2))
    else:
        print(render_text(findings, fail_level))

    failing = any(SEVERITY_ORDER[f.severity] >= SEVERITY_ORDER[fail_level] for f in findings)
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
