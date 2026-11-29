# Commits and pull requests

## Contents
- Commits
- Branches
- Sizing a PR
- Self-review checklist
- Writing the description
- Opening the PR
- Reviewing others' PRs

## Commits

[Conventional Commits](https://www.conventionalcommits.org/): `type(scope): subject`

- Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`, `revert`. Mark breaking changes with `!` (`feat(api)!: drop v1 orders`) or a `BREAKING CHANGE:` footer.
- The subject is imperative ("add", not "added"), lowercase after the type, has no trailing period, and is at most 72 characters.
- The body, wrapped at 72 columns, explains *why* and any trade-offs. The diff already shows *what*.
- Reference issues in a footer: `Closes #123`.
- Make each commit one logical change that builds and passes tests, so `git bisect` and reverts work.
- Conventional Commits enable automated changelogs and semver releases (release-please, semantic-release, changesets).
- Follow the repo's rules about trailers and attribution, and do not add any it forbids.

## Branches

- Use short-lived branches off `main`, named `type/short-description` (`feat/order-export`, `fix/login-redirect`). Follow any prefix rule the repo has.
- Rebase or merge `main` often. Long-lived branches create painful conflicts.
- Protect `main`: require PRs, passing checks, and at least one review.

## Sizing a PR

Small PRs get reviewed faster and more thoroughly, and they are safer to revert.

- Target fewer than about 400 changed lines of hand-written code. Lockfiles, generated code and snapshots do not count, but say they are there.
- Give each PR one purpose. Split it when you find yourself writing "also..." in the description:
  1. a preparatory refactor with no behaviour change,
  2. the feature behind a flag,
  3. cleanup and flag removal.
- Stacked PRs (Graphite, ghstack, `git town`) help when a feature needs several dependent steps.

## Self-review checklist

Before opening, read your own diff as if someone else wrote it:

- [ ] `python3 scripts/slop_check.py --base origin/main` is clean, or each finding has a justification.
- [ ] No debug output, commented-out code, stray files or unrelated formatting changes.
- [ ] Lint, type check and tests pass locally. You know which commands you ran.
- [ ] New behaviour has tests that fail without the change.
- [ ] Every spec acceptance criterion maps to a test (see `ci-specs.md`).
- [ ] Public API, config or schema changes are documented, with migrations included and reversible.
- [ ] No secrets, and no PII in logs.
- [ ] UI changes have screenshots or a short recording, and were checked with the keyboard and at mobile width.
- [ ] Performance-sensitive changes have benchmark numbers (see `ci-benchmarks.md`).

## Writing the description

Use the repo's PR template (`.github/pull_request_template.md`) if there is one. Otherwise use `assets/github/pull_request_template.md`. Sections:

- **Why**: the problem or goal, with a link to the issue or spec.
- **What**: the main changes, as short bullet points. Mention anything surprising.
- **How verified**: exact commands and results, manual test steps, screenshots. Be literal: "ran `pytest tests/orders` (42 passed)", not "tested thoroughly".
- **Risk and rollback**: what could break, how to detect it, how to undo it (revert, flag off, down migration).
- **Notes for reviewers**: where to start reading, and open questions.

Keep it specific and short. A description that could fit any PR adds nothing.

## Opening the PR

With the GitHub CLI:

```bash
git push -u origin HEAD
gh pr create --fill-first --base main        # or --title/--body-file
gh pr create --draft ...                     # when you want early feedback
```

Only push or open PRs when the user asked for it. Open as a draft when CI has not run yet or work is still in progress.

## Reviewing others' PRs

- Review the design first (is this the right change?), then correctness, then tests, then style. Leave style to the linters.
- Label comments: **blocking**, **suggestion**, **nit**, **question**.
- Suggest concrete changes (GitHub suggestion blocks) rather than vague concerns.
