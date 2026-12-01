#!/usr/bin/env python3
"""Generate pre-commit, PR template, spec template and GitHub Actions workflows
tailored to the detected stack.

Usage:
  scaffold.py ROOT [--pre-commit] [--pr-template] [--specs] [--ci-tests] [--ci-bench]
                   [--dependabot] [--all] [--dry-run] [--show PATH] [--force]
                   [--base-branch main] [--bench-cmd CMD] [--higher-is-better] [--tools-dir tools]

--dry-run lists what would be written (path and line count) without printing
contents; add --show PATH (repeatable) to print one generated file.

Existing files are never overwritten unless --force is given. Use --force only
to regenerate files good-help created; merge hand-edited configs manually.
Standard library only.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ASSETS = SCRIPTS.parent / "assets"
sys.path.insert(0, str(SCRIPTS))

from detect_stack import detect  # noqa: E402

NODE_INSTALL = {
    "npm": "npm ci",
    "pnpm": "pnpm install --frozen-lockfile",
    "yarn": "yarn install --immutable",
    "yarn-classic": "yarn install --frozen-lockfile",
    "bun": "bun install --frozen-lockfile",
}
NODE_RUN = {"npm": "npm run", "pnpm": "pnpm run", "yarn": "yarn run", "yarn-classic": "yarn run", "bun": "bun run"}
NODE_STEPS = [
    ("Lint", ("lint",)),
    ("Type check", ("typecheck", "type-check", "check-types", "tsc")),
    ("Unit tests", ("test:unit", "test")),
    ("Build", ("build",)),
    ("Acceptance tests (specs)", ("test:e2e", "e2e", "test:acceptance")),
]
BENCH_PATHS = {
    "python": ['"**/*.py"', "pyproject.toml"],
    "node": ['"**/*.ts"', '"**/*.tsx"', '"**/*.js"', '"**/*.jsx"', "package.json"],
    "go": ['"**/*.go"', "go.mod"],
    "rust": ['"**/*.rs"', "Cargo.toml"],
}


@dataclass
class Plan:
    root: Path
    dry_run: bool
    force: bool
    show: set[str] = field(default_factory=set)
    actions: list[str] = field(default_factory=list)
    previews: list[tuple[str, str]] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)
    written: set[str] = field(default_factory=set)

    def write(self, rel: str, content: str) -> None:
        if rel in self.written:  # helper scripts are requested by several generators
            return
        self.written.add(rel)
        target = self.root / rel
        if target.exists():
            if target.read_text(encoding="utf-8", errors="replace") == content:
                self.actions.append(f"unchanged  {rel}")
                return
            if not self.force:
                self.actions.append(f"skipped    {rel} (exists; merge by hand, or --force to regenerate)")
                self._preview(rel, content)
                return
        verb = "would write" if self.dry_run else ("overwrote " if target.exists() else "created   ")
        size = f" ({content.count(chr(10))} lines)" if self.dry_run else ""
        self.actions.append(f"{verb} {rel}{size}")
        if self.dry_run:
            self._preview(rel, content)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        if rel.endswith(".py") and content.startswith("#!"):
            target.chmod(0o755)

    def _preview(self, rel: str, content: str) -> None:
        # Contents are printed only on request, to keep dry runs cheap to read.
        if rel in self.show:
            self.previews.append((rel, content))


def asset(rel: str) -> str:
    return (ASSETS / rel).read_text(encoding="utf-8")


def indent(lines: list[str], spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else line for line in lines)


def drop_step(workflow: str, name: str) -> str:
    """Remove a `- name: <name>` step (and its body) from a job."""
    pattern = re.compile(rf"^(\s*)- name: {re.escape(name)}\n(?:\1  .*\n)*", re.MULTILINE)
    return pattern.sub("", workflow)


def filter_hooks(fragment: str, keep: set[str]) -> str:
    """Keep only hooks whose id is in `keep` inside a pre-commit fragment."""
    out, block, header = [], [], []
    in_hooks = False
    for line in fragment.splitlines():
        if line.strip() == "hooks:":
            in_hooks = True
            header.append(line)
            continue
        if not in_hooks:
            header.append(line)
            continue
        if line.startswith("      - id:"):
            if block:
                out.append(block)
            block = [line]
        else:
            block.append(line)
    if block:
        out.append(block)
    kept = [b for b in out if b[0].split("id:", 1)[1].strip() in keep]
    if not kept:
        return ""
    return "\n".join(header + [line for b in kept for line in b]) + "\n"


# --- stack helpers ---------------------------------------------------------


def node_pm(info: dict, root: Path) -> str:
    pm = next((p for p in info["package_managers"] if p in NODE_INSTALL), "npm")
    if pm == "yarn" and not (root / ".yarnrc.yml").exists():
        return "yarn-classic"
    return pm


def node_setup(info: dict, root: Path) -> list[str]:
    pm = node_pm(info, root)
    version_file = next((f for f in (".nvmrc", ".node-version") if (root / f).exists()), None)
    version = f"node-version-file: {version_file}" if version_file else 'node-version: "lts/*"'
    steps: list[str] = []
    if pm == "bun":
        steps += ["- uses: oven-sh/setup-bun@v2"]
    else:
        if pm == "pnpm":
            steps += ["- uses: pnpm/action-setup@v4"]
        cache = "yarn" if pm.startswith("yarn") else pm
        steps += ["- uses: actions/setup-node@v4", "  with:", f"    {version}", f"    cache: {cache}"]
    steps += ["- name: Install dependencies", f"  run: {NODE_INSTALL[pm]}"]
    return steps


def node_ci_steps(info: dict, root: Path, plan: Plan) -> list[str]:
    pm = node_pm(info, root)
    scripts = info.get("node_scripts", {})
    steps: list[str] = []
    for label, candidates in NODE_STEPS:
        script = next((c for c in candidates if c in scripts), None)
        if script is None:
            plan.hints.append(
                f'node: no {"/".join(candidates)} script in package.json, so the "{label}" step was left out.'
            )
            continue
        if label.startswith("Acceptance") and "playwright" in info["test_tools"]:
            steps += ["- name: Install Playwright browsers", "  run: npx playwright install --with-deps"]
        steps += [f"- name: {label}", f"  run: {NODE_RUN[pm]} {script}"]
    return steps


def python_env(info: dict, root: Path) -> tuple[list[str], str, str]:
    """Return (setup steps, run prefix, install command)."""
    pms = info["package_managers"]
    if "uv" in pms:
        install = "uv sync --all-extras"
        steps = [
            "- uses: astral-sh/setup-uv@v6",
            "  with:",
            "    enable-cache: true",
            "- name: Install dependencies",
            f"  run: {install}",
        ]
        return steps, "uv run ", install
    setup = ["- uses: actions/setup-python@v5", "  with:", '    python-version: "3.12"']
    if "poetry" in pms:
        install = "poetry install --all-extras"
        steps = [*setup, "- name: Install dependencies", "  run: |", "    pipx install poetry", f"    {install}"]
        return steps, "poetry run ", install
    if (root / "requirements-dev.txt").exists():
        install = "python -m pip install -r requirements-dev.txt"
    elif (root / "pyproject.toml").exists():
        install = 'python -m pip install -e ".[dev]"'
    elif (root / "requirements.txt").exists():
        install = "python -m pip install -r requirements.txt"
    else:
        install = "python -m pip install pytest pytest-cov ruff mypy"
    setup[-1:] = ['    python-version: "3.12"', "    cache: pip"]
    return [*setup, "- name: Install dependencies", f"  run: {install}"], "python -m ", install


def go_setup() -> list[str]:
    return ["- uses: actions/setup-go@v5", "  with:", "    go-version-file: go.mod"]


def rust_setup() -> list[str]:
    return ["- uses: dtolnay/rust-toolchain@stable", "- uses: Swatinem/rust-cache@v2"]


# --- generators ------------------------------------------------------------


def gen_pre_commit(info: dict, plan: Plan, tools_dir: str) -> None:
    stacks, linters = info["stacks"], set(info["linters"])
    parts = [asset("pre-commit/base.yaml")]
    if "python" in stacks:
        frag = asset("pre-commit/python.yaml")
        keep = {"ruff-check", "ruff-format"} | ({"mypy"} if "mypy" in linters else set())
        if "mypy" not in linters:
            plan.hints.append(
                "python: no mypy config found, so the mypy hook was left out. Add mypy or pyright for type checking."
            )
        parts.append(_filter_repos(frag, keep))
    if "node" in stacks:
        if "biome" in linters:
            parts.append(asset("pre-commit/node-biome.yaml"))
        else:
            keep = {t for t in ("prettier", "eslint", "tsc") if t in linters}
            if keep:
                parts.append(filter_hooks(asset("pre-commit/node.yaml"), keep))
            else:
                plan.hints.append(
                    "node: no ESLint, Prettier or Biome found. Add one (Biome is a fast all-in-one choice), then rerun."
                )
    if "go" in stacks:
        parts.append(asset("pre-commit/go.yaml"))
    if "rust" in stacks:
        parts.append(asset("pre-commit/rust.yaml"))
    if info["tooling"]["shell_scripts"]:
        parts.append(asset("pre-commit/shell.yaml"))
    if info["tooling"]["docker"]:
        parts.append(asset("pre-commit/docker.yaml"))
    if info["ci"]["github_actions"] or plan_has_ci(plan):
        parts.append(asset("pre-commit/github-actions.yaml"))
    parts.append(asset("pre-commit/slop.yaml").replace("tools/", f"{tools_dir}/"))
    header = "# Generated by good-help. Run `pre-commit autoupdate` to bump versions.\nrepos:\n"
    plan.write(".pre-commit-config.yaml", header + "".join(p for p in parts if p))
    copy_tool(plan, "slop_check.py", tools_dir)
    plan.hints.append("run once: pre-commit install --install-hooks --hook-type pre-commit --hook-type commit-msg")


def _filter_repos(fragment: str, keep: set[str]) -> str:
    """Split a fragment into `- repo:` blocks and filter hooks within each."""
    blocks = re.split(r"(?m)^(?=  - repo:)", fragment)
    return "".join(filter_hooks(b, keep) for b in blocks if b.strip())


def plan_has_ci(plan: Plan) -> bool:
    return any(".github/workflows/" in a for a in plan.actions)


def copy_tool(plan: Plan, name: str, tools_dir: str) -> None:
    plan.write(f"{tools_dir}/{name}", (SCRIPTS / name).read_text(encoding="utf-8"))


def gen_pr_template(plan: Plan, base: str, tools_dir: str) -> None:
    content = asset("github/pull_request_template.md")
    content = content.replace(
        "tools/slop_check.py --base origin/main", f"{tools_dir}/slop_check.py --base origin/{base}"
    )
    plan.write(".github/pull_request_template.md", content)


def specs_dir(info: dict) -> str:
    return next((d for d in info["specs"]["dirs"] if d != ".specify"), "specs")


def gen_specs(info: dict, plan: Plan) -> None:
    plan.write(f"{specs_dir(info)}/TEMPLATE.md", asset("specs/TEMPLATE.md"))


def test_dirs(root: Path, info: dict) -> list[str]:
    found = [
        d
        for d in ("tests", "test", "e2e", "src", "app", "lib", "pkg", "internal", "cmd", "spec")
        if (root / d).is_dir() and d != specs_dir(info)
    ]
    return found or ["."]


def gen_ci_tests(info: dict, root: Path, plan: Plan, base: str, tools_dir: str) -> None:
    stacks = info["stacks"]
    node_setup_block = indent(node_setup(info, root), 6) if "node" in stacks else ""
    pre_commit = asset("github/workflows/tests/pre-commit.yml").replace("__NODE_SETUP__", node_setup_block)
    parts = [asset("github/workflows/tests/header.yml").replace("__BASE_BRANCH__", base), pre_commit]

    if "python" in stacks:
        steps, run, _ = python_env(info, root)
        job = asset("github/workflows/tests/python.yml").replace("__PY_SETUP__", indent(steps, 6))
        job = job.replace("__PY_RUN__", run)
        linters, tools = set(info["linters"]), set(info["test_tools"])
        if "mypy" not in linters:
            job = drop_step(job, "Type check")
        if "ruff" not in linters:
            plan.hints.append("python: CI lints with ruff; add ruff to your dev dependencies.")
        if "coverage" not in tools:
            job = job.replace(" --cov --cov-report=xml", "")
            plan.hints.append("python: add pytest-cov to collect coverage in CI.")
        if not (root / "tests" / "acceptance").is_dir():
            job = job.replace(" --ignore=tests/acceptance", "")
            job = drop_step(job, "Acceptance tests (specs)")
            plan.hints.append(
                "python: no tests/acceptance folder, so the acceptance step was left out. Put spec tests there."
            )
        parts.append("\n" + job)

    if "node" in stacks:
        job = asset("github/workflows/tests/node.yml")
        job = job.replace("__NODE_SETUP__", node_setup_block)
        job = job.replace("__NODE_STEPS__", indent(node_ci_steps(info, root, plan), 6))
        parts.append("\n" + job)

    if "go" in stacks:
        parts.append("\n" + asset("github/workflows/tests/go.yml"))
    if "rust" in stacks:
        parts.append("\n" + asset("github/workflows/tests/rust.yml"))

    specs_job = asset("github/workflows/tests/specs.yml")
    specs_job = specs_job.replace("__SPECS_DIR__", specs_dir(info))
    specs_job = specs_job.replace("__TEST_DIRS__", " ".join(test_dirs(root, info)))
    parts.append("\n" + specs_job)

    content = "".join(parts).replace("tools/", f"{tools_dir}/")
    content = re.sub(r"\n{3,}", "\n\n", content)
    plan.write(".github/workflows/tests.yml", content)
    copy_tool(plan, "slop_check.py", tools_dir)
    copy_tool(plan, "spec_coverage.py", tools_dir)
    plan.hints.append("make the tests jobs required checks in branch protection once they pass on main.")


def bench_profile(info: dict, root: Path, plan: Plan) -> tuple[str, list[str], str, str]:
    """Return (stack, setup steps, install command, bench command) for the primary stack."""
    stacks = [s for s in info["stacks"] if s in BENCH_PATHS]
    if not stacks:
        raise SystemExit("error: no supported stack for benchmarks (python, node, go, rust). Use --bench-cmd.")
    stack = stacks[0]
    tools = set(info["test_tools"])
    if stack == "python":
        steps, run, install = python_env(info, root)
        if "pytest-benchmark" not in tools:
            plan.hints.append("python: add pytest-benchmark and put benchmarks in tests/benchmarks.")
        return stack, steps, install, f'{run}pytest tests/benchmarks --benchmark-only --benchmark-json="$BENCH_OUT"'
    if stack == "node":
        pm = node_pm(info, root)
        if "vitest" in tools:
            cmd = 'npx vitest bench --run --outputJson "$BENCH_OUT"'
        else:
            cmd = f"{NODE_RUN[pm]} bench"
            plan.hints.append(
                'node: the bench command must write results to "$BENCH_OUT"; vitest bench --outputJson is supported.'
            )
        return stack, node_setup(info, root), NODE_INSTALL[pm], cmd
    if stack == "go":
        return stack, go_setup(), "true", "go test -run '^$' -bench . -benchmem -count 10 ./... | tee \"$BENCH_OUT\""
    return stack, rust_setup(), "true", 'cargo bench -- --output-format bencher | tee "$BENCH_OUT"'


def gen_ci_bench(
    info: dict, root: Path, plan: Plan, base: str, tools_dir: str, bench_cmd: str | None, higher: bool
) -> None:
    stack, setup, install, cmd = bench_profile(info, root, plan)
    cmd = bench_cmd or cmd
    paths = [*BENCH_PATHS[stack], ".github/workflows/benchmarks.yml"]
    content = asset("github/workflows/benchmarks.yml")
    content = content.replace("__BASE_BRANCH__", base)
    content = content.replace("__PATHS__", indent([f"- {p}" for p in paths], 6))
    content = content.replace("__SETUP__", indent(setup, 6))
    content = content.replace("__INSTALL__", install)
    content = content.replace("__BENCH_CMD__", cmd)
    content = content.replace(" __DIRECTION__", " --higher-is-better" if higher else "")
    content = content.replace("tools/", f"{tools_dir}/")
    plan.write(".github/workflows/benchmarks.yml", content)
    copy_tool(plan, "bench_compare.py", tools_dir)
    plan.hints.append("benchmarks: keep the check informative until you know the runner noise, then make it required.")


def gen_dependabot(info: dict, plan: Plan) -> None:
    ecosystems = []
    pms = set(info["package_managers"])
    if "python" in info["stacks"]:
        ecosystems.append("uv" if "uv" in pms else "pip")
    if "node" in info["stacks"]:
        ecosystems.append("bun" if "bun" in pms else "npm")
    for stack, eco in (("go", "gomod"), ("rust", "cargo"), ("jvm", "maven" if "maven" in pms else "gradle")):
        if stack in info["stacks"]:
            ecosystems.append(eco)
    if info["tooling"]["docker"]:
        ecosystems.append("docker")
    ecosystems.append("github-actions")
    blocks = []
    for eco in ecosystems:
        blocks += [
            f'  - package-ecosystem: "{eco}"',
            '    directory: "/"',
            "    schedule:",
            '      interval: "weekly"',
            "    groups:",
            "      minor-and-patch:",
            '        update-types: ["minor", "patch"]',
        ]
    plan.write(".github/dependabot.yml", asset("github/dependabot.yml").replace("__ECOSYSTEMS__", "\n".join(blocks)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold good-help configs for a repository.")
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--pre-commit", action="store_true")
    parser.add_argument("--pr-template", action="store_true")
    parser.add_argument("--specs", action="store_true", help="add specs/TEMPLATE.md")
    parser.add_argument("--ci-tests", action="store_true")
    parser.add_argument("--ci-bench", action="store_true")
    parser.add_argument("--dependabot", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="list files instead of writing them")
    parser.add_argument(
        "--show", action="append", default=[], metavar="PATH", help="print this generated file (implies --dry-run)"
    )
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--base-branch", default="main")
    parser.add_argument("--bench-cmd", help='benchmark command; must write results to "$BENCH_OUT"')
    parser.add_argument("--higher-is-better", action="store_true", help="benchmarks report throughput/scores")
    parser.add_argument("--tools-dir", default="tools", help="where helper scripts are copied")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    chosen = [args.pre_commit, args.pr_template, args.specs, args.ci_tests, args.ci_bench, args.dependabot]
    if args.all:
        args.pre_commit = args.pr_template = args.specs = args.ci_tests = args.ci_bench = args.dependabot = True
    elif not any(chosen):
        parser.error(
            "choose at least one of --pre-commit --pr-template --specs --ci-tests --ci-bench --dependabot --all"
        )

    info = detect(root)
    show = {s.strip("/") for s in args.show}
    plan = Plan(root=root, dry_run=args.dry_run or bool(show), force=args.force, show=show)
    base, tools = args.base_branch, args.tools_dir.strip("/")

    if args.ci_tests:
        gen_ci_tests(info, root, plan, base, tools)
    if args.ci_bench:
        gen_ci_bench(info, root, plan, base, tools, args.bench_cmd, args.higher_is_better)
    if args.pre_commit:
        gen_pre_commit(info, plan, tools)
    if args.pr_template:
        gen_pr_template(plan, base, tools)
    if args.specs:
        gen_specs(info, plan)
    if args.dependabot:
        gen_dependabot(info, plan)

    print(f"good-help scaffold for {root} (stacks: {', '.join(info['stacks']) or 'none detected'})")
    for action in dict.fromkeys(plan.actions):
        print(f"  {action}")
    if plan.hints:
        print("next steps:")
        for hint in dict.fromkeys(plan.hints):
            print(f"  - {hint}")
    for rel, content in plan.previews:
        print(f"\n----- {rel} -----")  # slop-ok: preview header
        print(content.rstrip())
    missing = show - {rel for rel, _ in plan.previews}
    if missing:
        print(f"not generated by this run: {', '.join(sorted(missing))}", file=sys.stderr)
    elif plan.dry_run and not show and any(a.startswith(("would", "skipped")) for a in plan.actions):
        print("print a file with --show PATH")
    return 0


if __name__ == "__main__":
    sys.exit(main())
