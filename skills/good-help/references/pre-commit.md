# Pre-commit

## Contents
- Why and what
- Setup
- Hooks by stack
- Keeping it fast
- Same checks in CI
- Alternatives

## Why and what

Pre-commit hooks catch cheap problems (formatting, lint, leaked secrets, slop) in seconds on the developer's machine, before they cost a CI run and a review round. They do not replace CI. Anyone can skip a hook with `--no-verify`, so CI runs the same checks again.

A good hook set, in order:

1. **Hygiene**: trailing whitespace, final newline, mixed line endings, large files, merge conflict markers, YAML/JSON/TOML syntax, private keys.
2. **Formatters**: Ruff format, Prettier or Biome, gofmt, rustfmt, ktlint or Spotless. They auto-fix, so they go before the linters.
3. **Linters**: Ruff, ESLint or Biome, golangci-lint, Clippy, ShellCheck, hadolint, actionlint.
4. **Type checks**: mypy or pyright, `tsc --noEmit`. These are slower, so run them on pre-push or in CI if they take more than a few seconds.
5. **Secrets**: gitleaks.
6. **Slop**: `tools/slop_check.py --staged` from this skill.
7. **Commit message**: Conventional Commits check on the `commit-msg` stage.

## Setup

```bash
pipx install pre-commit        # or: uv tool install pre-commit / brew install pre-commit
python3 scripts/scaffold.py . --pre-commit
pre-commit install --install-hooks --hook-type pre-commit --hook-type commit-msg
pre-commit run --all-files     # first run; fix or baseline what it finds
pre-commit autoupdate          # bump hook versions; review the diff
```

`scaffold.py` assembles `.pre-commit-config.yaml` from `assets/pre-commit/` fragments that match the detected stack (`base` + `python`, `node`, `go`, `rust`, `docker`, `shell`, `github-actions`) and adds the local slop hook.

If the repo already has a config, do not overwrite it. Diff it against the generated one, and add only the missing pieces, the slop hook in particular:

```yaml
  - repo: local
    hooks:
      - id: good-help-slop
        name: good-help AI slop check
        entry: python3 tools/slop_check.py --staged
        language: system
        pass_filenames: false
        stages: [pre-commit]
```

### JS/TS projects that prefer Husky

Many JS teams use Husky and lint-staged instead of the Python pre-commit framework. Respect that choice:

```json
// package.json
"lint-staged": {
  "*.{ts,tsx,js,jsx}": ["eslint --fix", "prettier --write"],
  "*.{json,md,yml,css}": ["prettier --write"]
}
```

```sh
# .husky/pre-commit
npx lint-staged
python3 tools/slop_check.py --staged
```

```sh
# .husky/commit-msg
npx --no -- commitlint --edit "$1"
```

## Hooks by stack

| Stack | Formatter | Linter | Types |
| --- | --- | --- | --- |
| Python | `ruff format` | `ruff check --fix` | mypy or pyright |
| JS/TS | Prettier or Biome | ESLint (flat config) or Biome | `tsc --noEmit` |
| Go | gofmt / goimports | golangci-lint | compiler |
| Rust | rustfmt | clippy `-D warnings` | compiler |
| Java/Kotlin | Spotless / ktlint | Checkstyle, detekt | compiler |
| Shell | shfmt | ShellCheck | n/a |
| Docker | n/a | hadolint | n/a |
| GitHub Actions | n/a | actionlint | n/a |

## Keeping it fast

- Hooks run only on staged files by default. Keep it that way. Slow whole-project checks (full test suite, type check of a large project) belong on `pre-push` or in CI.
- Target under about five seconds for a typical commit. Developers disable slow hooks.
- Use `language: system` for tools the project already installs (eslint via `npx`, project-pinned mypy), so versions match CI.
- Exclude generated code and vendored folders with `exclude:`.

## Same checks in CI

Add a job that runs `pre-commit run --all-files` (the `pre-commit/action` action, or pre-commit.ci). The tests workflow from `scaffold.py --ci-tests` includes it.

## Alternatives

- **lefthook**: fast, language-agnostic, a single binary, popular in polyglot monorepos.
- **Husky + lint-staged**: the JS ecosystem standard.
- **prek**: a faster drop-in reimplementation of pre-commit.

Pick one per repo. The slop check works with any of them, because it is a plain command.
