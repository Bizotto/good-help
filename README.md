# good-help

An open source [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) that helps an agent build applications the way a careful senior engineer would. It respects the architecture you already have, runs lint and AI-slop checks before every commit, keeps pull requests reviewable, and sets up CI for spec-driven tests and benchmark regression gates.

> Português: veja [docs/PLAN.md](docs/PLAN.md) para o plano da skill.

## What it does

| Phase | What the skill does |
| --- | --- |
| **Build** | Detects your stack and architecture, then applies best practices for backend, frontend and LLM-powered features without fighting existing conventions. |
| **Commit** | Generates a `.pre-commit-config.yaml` for your stack (format, lint, type-check, secret scan) plus a local hook that flags AI slop in staged changes. |
| **Pull request** | Conventional Commits, small focused PRs, a PR template with a verification checklist, and a self-review pass before opening. |
| **CI** | GitHub Actions workflows for spec-driven tests (specs → acceptance tests → coverage of acceptance criteria) and benchmarks that compare against the base branch and fail on regressions. |

## Token budget

The agent never loads every guide. `SKILL.md` (about 1.6k tokens) carries the rules plus a generated route list that maps each task to exact line ranges, down to `###` subsections, so no second file is read on activation. A typical task then reads 1 to 3 sections (200 to 900 tokens) instead of the full 11k tokens of references. `INDEX.md` holds the full section map and is read only when no route fits. Script output is kept short too: `detect_stack.py` omits empty keys, and `scaffold.py --dry-run` lists files without printing them (`--show PATH` prints one). `scripts/build_index.py` regenerates the routes and the index, and CI fails if either is stale.

## Install

### As a Claude Code plugin

```bash
claude plugin marketplace add Bizotto/good-help
```

```bash
claude plugin install good-help@good-help
```

### As a plain skill

Copy `skills/good-help` into `~/.claude/skills/` (personal) or `.claude/skills/` (per project):

```bash
git clone https://github.com/Bizotto/good-help.git && cp -r good-help/skills/good-help ~/.claude/skills/
```

## Use it

Ask the agent in plain language, for example:

- "Start a new FastAPI + React app following good practices"
- "Set up pre-commit with lint and AI slop checks for this repo"
- "Review my staged changes for AI slop before I commit"
- "Create a CI workflow that runs our specs and benchmarks on every PR"

The scripts also work on their own, with only the Python 3.10+ standard library:

```bash
python3 skills/good-help/scripts/detect_stack.py .
```

```bash
python3 skills/good-help/scripts/slop_check.py --staged
```

```bash
python3 skills/good-help/scripts/scaffold.py . --all --dry-run
python3 skills/good-help/scripts/scaffold.py . --ci-tests --show .github/workflows/tests.yml
```

```bash
python3 skills/good-help/scripts/spec_coverage.py --specs specs --tests tests src
```

```bash
python3 skills/good-help/scripts/bench_compare.py base.json head.json --threshold 10
```

## Layout

```
skills/good-help/
  SKILL.md          entry point: rules, phases and generated task routes (~1.6k tokens, loaded on trigger)
  INDEX.md          generated fallback: every section, scripts, assets
  references/       best-practice guides loaded on demand
  scripts/          detect_stack.py, slop_check.py, scaffold.py, spec_coverage.py, bench_compare.py
  assets/           pre-commit fragments, PR template, CI workflows, spec template, dependabot
  evals/            test prompts for the skill
tests/              unit tests for the scripts
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New slop rules, stack support and workflow templates are very welcome.

## License

[MIT](LICENSE)
