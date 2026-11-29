---
name: good-help
description: Best-practice companion for building and shipping applications. Use it whenever the user starts a new app or feature, asks for backend, frontend, architecture or LLM/AI-feature guidance, wants to set up or run pre-commit hooks, lint, formatters or secret scanning, asks to check code for "AI slop" or low-quality generated code, is about to commit or open a pull request, or wants GitHub Actions CI for tests, specs, acceptance criteria or benchmarks. Also use it when the user says "follow good practices", "set this project up properly", "review before I commit", or "add CI", even if they do not name the skill.
---

# good-help

Help the user build software the way a careful senior engineer would: understand what already exists, change it in small verified steps, and leave automation behind so quality does not depend on memory.

The skill covers four phases. Work out which phase the request is in, load only the references that phase needs, and skip phases the user did not ask for.

| Phase | Typical request | Load |
| --- | --- | --- |
| 0. Understand | any request in an unfamiliar repo | run `scripts/detect_stack.py` |
| 1. Build | "create an API", "add a page", "add an LLM feature" | `architecture.md` + the matching domain reference |
| 2. Commit | "set up pre-commit", "check for slop", "ready to commit" | `pre-commit.md`, `ai-slop.md` |
| 3. Pull request | "open a PR", "write the PR description" | `pull-requests.md` |
| 4. CI | "add CI", "run specs in CI", "benchmark on PRs" | `ci-specs.md`, `ci-benchmarks.md` |

All paths below are relative to this skill's directory.

## Phase 0: Understand before you prescribe

Run the detector first. It reads manifests and folder layout and prints JSON:

```bash
python3 scripts/detect_stack.py <repo-root>
```

It reports languages, package managers, frameworks, test runners, existing linters, CI, pre-commit status, and the most likely architecture style (layered, hexagonal/clean, feature-sliced, MVC, monorepo). Read the output, then confirm anything surprising by opening the files it points to.

Why this matters: the most common way to make a codebase worse is to bring in a "best practice" that clashes with the conventions already there. Consistency with the existing code beats a locally better pattern. If the existing architecture is actually causing problems, say so and propose an ADR. Do not quietly start a second style.

For a **brand-new project** there is nothing to detect. Ask at most two questions (main language/framework, and whether it is a web app, an API, a library or a CLI), then follow the "New project" section in `references/architecture.md`.

## Phase 1: Build

Load `references/architecture.md` first, then only what the task touches:

- Server, API, database, jobs, auth: `references/backend.md`
- UI, components, state, styling, accessibility: `references/frontend.md`
- A feature that calls an LLM (chat, RAG, agents, extraction, classification): `references/ai-engineering.md`
- How you, the agent, should work so the output does not read as generated: `references/ai-assisted-dev.md`. Skim it at least once per session.

Working loop for each change:

1. **State the acceptance criteria** in one to five bullet points before writing code. If the project uses specs (`specs/`, `*.feature`, `docs/specs`), write or update the spec first. See `references/ci-specs.md`.
2. **Find the nearest existing example** of the same kind of thing (another endpoint, component or job) and mirror its structure, naming, error handling and tests.
3. **Make the smallest change that meets the criteria.** No speculative abstractions, no new dependency unless it clearly earns its place. Say so when you add one.
4. **Test at the right level**: unit tests for logic, integration tests at boundaries (HTTP, DB, queue), and an end-to-end or acceptance test only for the critical path.
5. **Run the project's own checks** (lint, types, tests) before calling it done. Report failures honestly.

## Phase 2: Commit

Load `references/pre-commit.md` and `references/ai-slop.md`.

**If the repo has no pre-commit setup**, generate one for the detected stack:

```bash
python3 scripts/scaffold.py <repo-root> --pre-commit --dry-run   # preview
python3 scripts/scaffold.py <repo-root> --pre-commit             # write
```

This writes `.pre-commit-config.yaml` with format, lint, type-check, secret scanning and the good-help slop hook, and copies `slop_check.py` into `tools/` so the hook has no external dependency. Then tell the user to run `pre-commit install` once (or run it yourself if they agreed). An existing config is never overwritten. Merge by hand and explain what you added.

**Before every commit**, whether or not hooks are installed:

```bash
python3 scripts/slop_check.py --staged
```

Treat its findings as a review prompt, not a verdict. Fix real slop. For a false positive, add a `slop-ok` comment on that line with a short reason, so the next reader knows it was intentional. Then run the project's linters and tests.

Commit messages follow Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `ci:`, `chore:`). The subject is imperative, at most 72 characters, and explains intent. The body explains *why* when it is not obvious. One logical change per commit.

## Phase 3: Pull request

Load `references/pull-requests.md`.

- If the repo has no PR template, offer `scripts/scaffold.py <root> --pr-template`.
- Before opening, review your own diff: run `slop_check.py` against the base branch (`--base origin/main`), reread every hunk, and remove debug output, commented-out code and unrelated changes.
- Aim for fewer than about 400 changed lines of non-generated code. If it is bigger, propose a split (prep refactor, then feature, then cleanup).
- The description covers what changed and why, how it was verified (the commands you ran and their results), risks and rollback, and screenshots for UI changes. Never claim verification you did not do.

## Phase 4: CI

Load `references/ci-specs.md` for tests and `references/ci-benchmarks.md` for benchmarks.

```bash
python3 scripts/scaffold.py <repo-root> --ci-tests --ci-bench --dry-run
```

This produces:

- `.github/workflows/tests.yml`: lint, type-check, unit and integration tests, spec/acceptance tests, coverage upload, with dependency caching and concurrency cancellation.
- `.github/workflows/benchmarks.yml`: runs benchmarks on the PR and on the base branch on the same runner, compares them, comments the delta on the PR, and fails when a benchmark regresses past a threshold (10% by default).
- `specs/TEMPLATE.md`: a spec format whose acceptance criteria map one-to-one to tests.
- `tools/spec_coverage.py` and `tools/bench_compare.py`: the scripts the workflows call. They are copied into the repo so CI does not depend on this skill being installed.
- With `--dependabot`, `.github/dependabot.yml` for weekly grouped dependency updates.

Check spec traceability locally with `python3 scripts/spec_coverage.py --specs specs --tests tests src`, and compare two benchmark runs with `python3 scripts/bench_compare.py base.json head.json --threshold 10`.

Generated workflows are a starting point. Open them, adapt the commands to the project's real scripts (`package.json` scripts, `Makefile`, `pyproject` tasks), and remove jobs that do not apply. Actions are pinned to major versions. Mention that pinning to commit SHAs is stricter if the user cares about supply-chain hardening.

## Output expectations

- When you set something up, end with a short list of the files created or changed and the one or two commands the user should run next.
- When you review, group findings by severity (blocking, should fix, nit), each with a file:line and a concrete fix.
- Keep explanations in the user's language. Generated config, code comments and commit messages follow the repo's existing language (English by default).
