#!/usr/bin/env python3
"""Detect a repository's stack, tooling and likely architecture style.

Prints JSON so an agent (or a human with jq) can decide which best practices
and templates apply. Keys whose value is false, null or empty are left out to keep
the output short: a missing key means "not found". --full prints every key.
Standard library only.

Usage: detect_stack.py [ROOT] [--pretty] [--full]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:  # Python 3.11+
    import tomllib
except ImportError:  # pragma: no cover - Python 3.10
    tomllib = None

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "vendor",
    ".tox",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "coverage",
    ".turbo",
    ".idea",
    ".vscode",
}
MAX_DEPTH = 4
GOOD_HELP_TOOLS = {"slop_check.py", "spec_coverage.py", "bench_compare.py"}

LANGUAGE_BY_EXT = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
    ".swift": "swift",
    ".vue": "vue",
    ".svelte": "svelte",
    ".sh": "shell",
    ".dart": "dart",
    ".ex": "elixir",
    ".exs": "elixir",
}

NODE_FRAMEWORKS = {
    "next": "nextjs",
    "react": "react",
    "vue": "vue",
    "nuxt": "nuxt",
    "svelte": "svelte",
    "@sveltejs/kit": "sveltekit",
    "@angular/core": "angular",
    "solid-js": "solid",
    "astro": "astro",
    "@remix-run/react": "remix",
    "react-router": "react-router",
    "express": "express",
    "fastify": "fastify",
    "@nestjs/core": "nestjs",
    "hono": "hono",
    "koa": "koa",
    "react-native": "react-native",
    "expo": "expo",
    "electron": "electron",
    "vite": "vite",
    "tailwindcss": "tailwind",
    "prisma": "prisma",
    "drizzle-orm": "drizzle",
    "@trpc/server": "trpc",
    "graphql": "graphql",
    "ai": "vercel-ai-sdk",
    "@anthropic-ai/sdk": "anthropic-sdk",
    "openai": "openai-sdk",
    "langchain": "langchain",
    "@langchain/core": "langchain",
    "zod": "zod",
}
NODE_TEST_TOOLS = {
    "vitest": "vitest",
    "jest": "jest",
    "@playwright/test": "playwright",
    "cypress": "cypress",
    "mocha": "mocha",
    "@testing-library/react": "testing-library",
    "msw": "msw",
    "@cucumber/cucumber": "cucumber",
}
NODE_LINTERS = {
    "eslint": "eslint",
    "prettier": "prettier",
    "@biomejs/biome": "biome",
    "typescript": "tsc",
    "husky": "husky",
    "lint-staged": "lint-staged",
    "@commitlint/cli": "commitlint",
    "lefthook": "lefthook",
    "size-limit": "size-limit",
}
PY_FRAMEWORKS = {
    "django": "django",
    "fastapi": "fastapi",
    "flask": "flask",
    "starlette": "starlette",
    "litestar": "litestar",
    "sqlalchemy": "sqlalchemy",
    "pydantic": "pydantic",
    "celery": "celery",
    "anthropic": "anthropic-sdk",
    "openai": "openai-sdk",
    "langchain": "langchain",
    "llama-index": "llamaindex",
    "streamlit": "streamlit",
    "typer": "typer",
    "click": "click",
    "alembic": "alembic",
}
PY_TEST_TOOLS = {
    "pytest": "pytest",
    "pytest-benchmark": "pytest-benchmark",
    "hypothesis": "hypothesis",
    "pytest-bdd": "pytest-bdd",
    "behave": "behave",
    "testcontainers": "testcontainers",
    "playwright": "playwright",
    "coverage": "coverage",
    "pytest-cov": "coverage",
}
PY_LINTERS = {
    "ruff": "ruff",
    "black": "black",
    "flake8": "flake8",
    "mypy": "mypy",
    "pyright": "pyright",
    "pylint": "pylint",
    "isort": "isort",
    "pre-commit": "pre-commit",
}

ARCH_SIGNALS = {
    "hexagonal-clean": [
        {"domain"},
        {"application", "usecases", "use_cases", "use-cases"},
        {"infrastructure", "adapters", "infra", "ports"},
    ],
    "layered": [
        {"controllers", "handlers", "routes", "api"},
        {"services", "service"},
        {"repositories", "repository", "dao", "models"},
    ],
    "feature-sliced": [
        {"shared"},
        {"entities"},
        {"features"},
        {"widgets", "pages", "app"},
    ],
    "mvc": [{"models"}, {"views", "templates"}, {"controllers"}],
}


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _read_toml(path: Path) -> dict:
    if tomllib is None:
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _walk(root: Path):
    """Yield files up to MAX_DEPTH, skipping dependency and build folders."""
    stack = [(root, 0)]
    while stack:
        current, depth = stack.pop()
        try:
            entries = list(current.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_dir():
                if entry.name not in IGNORED_DIRS and depth < MAX_DEPTH:
                    stack.append((entry, depth + 1))
            else:
                yield entry


def _dir_names(root: Path) -> set[str]:
    names: set[str] = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts) or len(rel.parts) > MAX_DEPTH:
            continue
        if path.is_dir():
            names.add(path.name.lower())
    return names


def _match_deps(deps: set[str], table: dict[str, str]) -> set[str]:
    return {label for dep, label in table.items() if dep in deps}


def _python_deps(root: Path) -> set[str]:
    deps: set[str] = set()
    pyproject = _read_toml(root / "pyproject.toml")
    project = pyproject.get("project", {})
    raw = list(project.get("dependencies", []))
    for group in project.get("optional-dependencies", {}).values():
        raw.extend(group)
    for group in pyproject.get("dependency-groups", {}).values():
        raw.extend(item for item in group if isinstance(item, str))
    poetry = pyproject.get("tool", {}).get("poetry", {})
    raw.extend(poetry.get("dependencies", {}).keys())
    for group in poetry.get("group", {}).values():
        raw.extend(group.get("dependencies", {}).keys())
    for req in root.glob("requirements*.txt"):
        try:
            raw.extend(req.read_text(encoding="utf-8").splitlines())
        except OSError:
            continue
    if not pyproject and (root / "pyproject.toml").exists():
        # tomllib unavailable (Python < 3.11): fall back to a rough scan of the raw text.
        text = (root / "pyproject.toml").read_text(encoding="utf-8")
        raw.extend(re.findall(r'"([A-Za-z0-9_.\-]+)', text))
        deps.update(m.lower() for m in re.findall(r"^\[tool\.([A-Za-z0-9_-]+)", text, re.MULTILINE))
    for item in raw:
        name = re.split(r"[\s<>=!~\[;@]", item.strip(), maxsplit=1)[0].lower()
        if name and not name.startswith("#"):
            deps.add(name.replace("_", "-"))
    for tool in ("ruff", "mypy", "pyright", "black", "isort", "pylint"):
        if tool in pyproject.get("tool", {}):
            deps.add(tool)
    return deps


def _node_deps(pkg: dict) -> set[str]:
    deps: set[str] = set()
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        deps.update(pkg.get(key, {}).keys())
    return deps


def detect(root: Path) -> dict:
    root = root.resolve()
    files = list(_walk(root))
    names = {f.name for f in files}
    rel_paths = {f.relative_to(root).as_posix() for f in files}

    lang_counts: dict[str, int] = {}
    for f in files:
        if f.name in GOOD_HELP_TOOLS:  # copies made by scaffold.py say nothing about the stack
            continue
        lang = LANGUAGE_BY_EXT.get(f.suffix.lower())
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    languages = sorted(lang_counts, key=lambda k: -lang_counts[k])

    stacks: list[str] = []
    package_managers: list[str] = []
    frameworks: set[str] = set()
    test_tools: set[str] = set()
    linters: set[str] = set()
    scripts: dict[str, str] = {}

    pkg_path = root / "package.json"
    if pkg_path.exists():
        stacks.append("node")
        pkg = _read_json(pkg_path)
        deps = _node_deps(pkg)
        frameworks |= _match_deps(deps, NODE_FRAMEWORKS)
        test_tools |= _match_deps(deps, NODE_TEST_TOOLS)
        linters |= _match_deps(deps, NODE_LINTERS)
        scripts = {k: v for k, v in pkg.get("scripts", {}).items() if isinstance(v, str)}
        if (root / "pnpm-lock.yaml").exists():
            package_managers.append("pnpm")
        elif (root / "yarn.lock").exists():
            package_managers.append("yarn")
        elif (root / "bun.lockb").exists() or (root / "bun.lock").exists():
            package_managers.append("bun")
        else:
            package_managers.append("npm")
        if "typescript" not in languages and (root / "tsconfig.json").exists():
            languages.append("typescript")

    py_markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "Pipfile")
    if any((root / m).exists() for m in py_markers):
        stacks.append("python")
        deps = _python_deps(root)
        frameworks |= _match_deps(deps, PY_FRAMEWORKS)
        test_tools |= _match_deps(deps, PY_TEST_TOOLS)
        linters |= _match_deps(deps, PY_LINTERS)
        if (root / "uv.lock").exists():
            package_managers.append("uv")
        elif (root / "poetry.lock").exists():
            package_managers.append("poetry")
        elif (root / "Pipfile").exists():
            package_managers.append("pipenv")
        else:
            package_managers.append("pip")
        if (root / "manage.py").exists():
            frameworks.add("django")

    if (root / "go.mod").exists():
        stacks.append("go")
        package_managers.append("go-modules")
        gomod = (root / "go.mod").read_text(encoding="utf-8", errors="ignore")
        for mod, label in {
            "gin-gonic/gin": "gin",
            "labstack/echo": "echo",
            "go-chi/chi": "chi",
            "gofiber/fiber": "fiber",
            "gorm.io/gorm": "gorm",
        }.items():
            if mod in gomod:
                frameworks.add(label)
        test_tools.add("go-test")
        if ".golangci.yml" in names or ".golangci.yaml" in names:
            linters.add("golangci-lint")

    if (root / "Cargo.toml").exists():
        stacks.append("rust")
        package_managers.append("cargo")
        cargo = (root / "Cargo.toml").read_text(encoding="utf-8", errors="ignore")
        for crate in ("axum", "actix-web", "tokio", "rocket", "criterion", "divan", "serde"):
            if re.search(rf"^\s*{re.escape(crate)}\s*=", cargo, re.MULTILINE):
                (test_tools if crate in ("criterion", "divan") else frameworks).add(crate)
        test_tools.add("cargo-test")

    if names & {"pom.xml", "build.gradle", "build.gradle.kts"}:
        stacks.append("jvm")
        package_managers.append("maven" if "pom.xml" in names else "gradle")
        for f in files:
            if f.name in ("pom.xml", "build.gradle", "build.gradle.kts"):
                text = f.read_text(encoding="utf-8", errors="ignore")
                if "spring-boot" in text:
                    frameworks.add("spring-boot")
                if "jmh" in text:
                    test_tools.add("jmh")

    if (root / "Gemfile").exists():
        stacks.append("ruby")
        package_managers.append("bundler")
        if (root / "config" / "routes.rb").exists():
            frameworks.add("rails")

    if (root / "composer.json").exists():
        stacks.append("php")
        package_managers.append("composer")
        if (root / "artisan").exists():
            frameworks.add("laravel")

    # Source files without a manifest (scripts, early-stage repos) still count.
    for lang, stack in (
        ("python", "python"),
        ("typescript", "node"),
        ("javascript", "node"),
        ("go", "go"),
        ("rust", "rust"),
    ):
        if lang in lang_counts and stack not in stacks:
            stacks.append(stack)

    for cfg, tool in {
        "eslint.config.js": "eslint",
        "eslint.config.mjs": "eslint",
        "eslint.config.ts": "eslint",
        ".eslintrc.json": "eslint",
        ".eslintrc.js": "eslint",
        ".eslintrc.cjs": "eslint",
        ".prettierrc": "prettier",
        "prettier.config.js": "prettier",
        "biome.json": "biome",
        "biome.jsonc": "biome",
        "ruff.toml": "ruff",
        ".ruff.toml": "ruff",
        "mypy.ini": "mypy",
        "pyrightconfig.json": "pyright",
        ".golangci.yml": "golangci-lint",
        "rustfmt.toml": "rustfmt",
        "clippy.toml": "clippy",
        "lefthook.yml": "lefthook",
        "commitlint.config.js": "commitlint",
        ".editorconfig": "editorconfig",
    }.items():
        if cfg in names:
            linters.add(tool)

    dirs = _dir_names(root)
    monorepo_tools = [
        t
        for t, marker in {
            "pnpm-workspaces": "pnpm-workspace.yaml",
            "turborepo": "turbo.json",
            "nx": "nx.json",
            "lerna": "lerna.json",
        }.items()
        if (root / marker).exists()
    ]
    if pkg_path.exists() and "workspaces" in _read_json(pkg_path):
        monorepo_tools.append("npm-workspaces")
    if "[workspace]" in (
        (root / "Cargo.toml").read_text(encoding="utf-8", errors="ignore") if (root / "Cargo.toml").exists() else ""
    ):
        monorepo_tools.append("cargo-workspace")
    if (root / "go.work").exists():
        monorepo_tools.append("go-workspace")
    is_monorepo = bool(monorepo_tools) or {"apps", "packages"} <= dirs

    arch_scores = {}
    for style, groups in ARCH_SIGNALS.items():
        hits = sum(1 for group in groups if group & dirs)
        arch_scores[style] = hits / len(groups)
    if {"features", "modules"} & dirs and arch_scores.get("feature-sliced", 0) < 0.75:
        arch_scores["vertical-slices"] = 0.67
    best = max(arch_scores.items(), key=lambda kv: kv[1]) if arch_scores else ("unknown", 0)
    architecture = {
        "style": best[0] if best[1] >= 0.66 else "unknown",
        "confidence": round(best[1], 2),
        "monorepo": is_monorepo,
        "monorepo_tools": monorepo_tools,
        "signals": sorted(
            dirs & {d for groups in ARCH_SIGNALS.values() for g in groups for d in g}
            | (dirs & {"features", "modules", "apps", "packages"})
        ),
    }
    if frameworks & {"django", "rails", "laravel", "nestjs", "spring-boot"} and architecture["style"] == "unknown":
        architecture["style"] = "framework-mvc"
        architecture["confidence"] = 0.6

    workflows = sorted(p for p in rel_paths if p.startswith(".github/workflows/"))
    ci = {
        "github_actions": workflows,
        "gitlab": (root / ".gitlab-ci.yml").exists(),
        "has_test_workflow": any(re.search(r"test|ci", p) for p in workflows),
        "has_benchmark_workflow": any("bench" in p for p in workflows),
    }

    spec_dirs = [d for d in ("specs", "spec", "docs/specs", "features", ".specify") if (root / d).is_dir()]
    feature_files = sorted(p for p in rel_paths if p.endswith(".feature"))

    tooling = {
        "pre_commit": (root / ".pre-commit-config.yaml").exists(),
        "husky": (root / ".husky").is_dir(),
        "lefthook": "lefthook.yml" in names or "lefthook.yaml" in names,
        "pr_template": any(p.lower().endswith("pull_request_template.md") for p in rel_paths),
        "docker": "Dockerfile" in names
        or any(n.startswith("docker-compose") or n.startswith("compose.") for n in names),
        "devcontainer": (root / ".devcontainer").is_dir(),
        "adr_dir": next((d for d in ("docs/adr", "docs/decisions", "adr") if (root / d).is_dir()), None),
        "dependabot_or_renovate": (root / ".github" / "dependabot.yml").exists()
        or any(n.startswith("renovate") for n in names),
        "editorconfig": ".editorconfig" in names,
        "shell_scripts": "shell" in lang_counts,
    }

    kind = []
    fe = {"nextjs", "react", "vue", "nuxt", "svelte", "sveltekit", "angular", "solid", "astro", "remix"}
    be = {
        "express",
        "fastify",
        "nestjs",
        "hono",
        "koa",
        "django",
        "fastapi",
        "flask",
        "litestar",
        "gin",
        "echo",
        "chi",
        "fiber",
        "axum",
        "actix-web",
        "rocket",
        "spring-boot",
        "rails",
        "laravel",
    }
    ai = {"anthropic-sdk", "openai-sdk", "langchain", "llamaindex", "vercel-ai-sdk"}
    if frameworks & fe:
        kind.append("frontend")
    if frameworks & be:
        kind.append("backend")
    if frameworks & ai:
        kind.append("llm-features")
    if frameworks & {"react-native", "expo"}:
        kind.append("mobile")

    return {
        "root": str(root),
        "empty": not files or all(f.name.startswith(".") for f in files),
        "languages": languages,
        "stacks": stacks,
        "package_managers": package_managers,
        "frameworks": sorted(frameworks),
        "app_kind": kind,
        "test_tools": sorted(test_tools),
        "linters": sorted(linters),
        "node_scripts": scripts,
        "architecture": architecture,
        "specs": {"dirs": spec_dirs, "feature_files": feature_files[:20]},
        "ci": ci,
        "tooling": tooling,
    }


def prune(value: object) -> object:
    """Drop false, null and empty values, recursively. Numbers (including 0) are kept."""
    if isinstance(value, dict):
        pruned = {k: prune(v) for k, v in value.items()}
        return {k: v for k, v in pruned.items() if v is not None and v is not False and v not in ("", [], {})}
    if isinstance(value, list):
        return [prune(v) for v in value]
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="repository root (default: .)")
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")
    parser.add_argument("--full", action="store_true", help="include false, null and empty keys")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    info = detect(root)
    print(json.dumps(info if args.full else prune(info), indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
