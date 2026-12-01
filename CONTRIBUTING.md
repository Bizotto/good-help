# Contributing

Thanks for helping improve good-help.

## Ground rules

- Keep `SKILL.md` short. It routes; details belong in `references/`.
- `skills/good-help/INDEX.md` and the routes block in `SKILL.md` are generated. After editing a reference, script or asset, run `python3 skills/good-help/scripts/build_index.py`. To route a new task, add it to `ROUTES` in that script; a route can point at a `##` section or a `###` subsection, and headings must be unique within a file. CI fails if either is stale.
- Scripts use only the Python standard library (3.10+) so they run anywhere, including CI, without installing anything.
- Every recommendation should say **why**, not just **what**. Agents follow reasons better than rules in all caps.
- Prefer widely adopted, maintained tools. Pin versions in templates.

## Development

```bash
python3 -m unittest discover -s tests -v
```

```bash
pre-commit run --all-files
```

## Adding a slop rule

1. Add the rule to `RULES` in `skills/good-help/scripts/slop_check.py` with an id, severity, a regex, and a one-line fix hint.
2. Document the pattern in `skills/good-help/references/ai-slop.md`.
3. Add a positive and a negative case in `tests/test_slop_check.py`.

## Adding a stack

1. Teach `detect_stack.py` to recognise it (manifest files, frameworks).
2. Add a pre-commit fragment in `skills/good-help/assets/pre-commit/`.
3. Add CI steps in the test and benchmark workflow templates.
4. Add a fixture test in `tests/test_detect_stack.py`.

## Commits and pull requests

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `ci:`, `chore:`). Keep PRs small and focused, and fill in the PR template.
