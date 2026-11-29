---
name: good-help
description: Best-practice companion for building and shipping applications. Use it whenever the user starts a new app or feature, asks for backend, frontend, architecture or LLM/AI-feature guidance, wants to set up or run pre-commit hooks, lint, formatters or secret scanning, asks to check code for "AI slop" or low-quality generated code, is about to commit or open a pull request, or wants GitHub Actions CI for tests, specs, acceptance criteria or benchmarks. Also use it when the user says "follow good practices", "set this project up properly", "review before I commit", or "add CI", even if they do not name the skill.
---

# good-help

Help the user build software the way a careful senior engineer would: understand what exists, change it in small verified steps, and leave automation behind so quality does not depend on memory.

## How to load context (keep token use low)

1. Read `INDEX.md` (about 1.6k tokens). It maps each task to exact `file:start-end` sections and lists every script and asset.
2. Open only those line ranges (`Read` with `offset`/`limit`, or `sed -n 'a,bp'`). Never load all references. Most tasks need 1 to 3 sections.
3. Skip phases the user did not ask for.

All paths are relative to this skill's directory.

## Non-negotiables

- **Detect before you prescribe.** In an existing repo, run `python3 scripts/detect_stack.py <root>` first and follow the conventions it reveals. Consistency with the existing code beats a locally better pattern. Raise harmful conventions separately, as an ADR proposal, instead of starting a second style. For a brand-new repo, ask at most two questions (language/framework, and app/API/library/CLI), then use the defaults.
- **Acceptance criteria first.** State them in one to five bullets, or write or update the spec if the repo has `specs/`, before writing code.
- **Mirror the nearest existing example**, make the smallest change that meets the criteria, and test at the right level.
- **Verify, then report honestly.** Run the project's lint, types and tests. Say what you ran and what you did not verify.
- **Never overwrite existing config.** `scaffold.py` skips existing files. Merge by hand and explain what you added.
- **Slop check before every commit:** `python3 scripts/slop_check.py --staged` (or `--base origin/main` before a PR). Treat findings as review prompts. Fix the real ones, and mark deliberate cases with `slop-ok: <reason>`.
- **Commits** follow Conventional Commits, one logical change each, and respect the repo's rules on trailers. Push or open PRs only when the user asks.

## Phases at a glance

| Phase | Do | INDEX task |
| --- | --- | --- |
| Build | detect, then follow architecture + domain sections | "Start a new project", "Backend endpoint", "UI page", "Feature that calls an LLM" |
| Commit | `scaffold.py <root> --pre-commit`, then `pre-commit install`; slop check | "Set up pre-commit", "Check for AI slop", "Commit message" |
| Pull request | self-review, size under about 400 lines, honest description | "Open a pull request" |
| CI | `scaffold.py <root> --ci-tests --ci-bench --dry-run`, then adapt commands to the repo | "CI for tests and specs", "CI for benchmarks" |

`scaffold.py --all` also adds the PR template, `specs/TEMPLATE.md` and `dependabot.yml`, and copies its helper scripts into `tools/` so the project's CI does not depend on this skill.

## Output

- After setup: list the files created or changed, plus the one or two commands to run next.
- After a review: findings grouped as blocking, should fix or nit, each with `file:line` and a concrete fix.
- Talk in the user's language. Code, config and commit messages follow the repo's language (English by default).
