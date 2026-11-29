# AI slop catalogue

"Slop" is code or prose that looks plausible but adds noise, hides bugs or signals that nobody reviewed it. `scripts/slop_check.py` flags the mechanical patterns below. The judgement calls at the end need a human or agent review.

## Running the checker

```bash
python3 scripts/slop_check.py --staged                # staged changes (pre-commit)
python3 scripts/slop_check.py --base origin/main      # whole branch vs base (before a PR)
python3 scripts/slop_check.py path/to/file.py src/    # specific files or folders
python3 scripts/slop_check.py --staged --format json  # machine-readable output
```

- Only **added lines** are checked in diff modes, so legacy code does not block your commit.
- Exit code 1 when any `error` finding exists. `warning` and `info` findings are reported but do not fail unless `--strict` is set.
- Silence a deliberate case with `slop-ok` in a comment on the same line, plus a reason: `except Exception:  # slop-ok: top-level CLI guard logs and exits`.
- Disable rules for a repo with `--disable RULE_ID,RULE_ID`, or set `GOOD_HELP_SLOP_DISABLE`.
- Skip paths with `--exclude GLOB` or a `.slopignore` file (one glob per line) at the repo root. Lockfiles, minified files and binaries are skipped by default.
- `--list-rules` prints every rule id and its severity.

## Rules

| id | severity | what it catches | fix |
| --- | --- | --- | --- |
| `placeholder` | error | comments like `TODO: implement`, `your code here`, `rest of the code`, `... existing code ...` | finish the code or state the gap in the PR |
| `not-implemented` | warning | `raise NotImplementedError`, `throw new Error("not implemented")`, `todo!()` | implement it; mark abstract methods `slop-ok` |
| `conversation-leak` | error | text addressed to a chat user: "Here's the updated code", "I hope this helps", "As an AI", "Certainly!" | delete it |
| `merge-marker` | error | `<<<<<<<`, `=======`, `>>>>>>>` | resolve the conflict |
| `secret` | error | private keys and common token formats (AWS, GitHub, OpenAI/Anthropic-style, Slack) | remove, rotate, load from env |
| `swallowed-exception` | warning | `except: pass`, `except Exception: pass`, empty `catch {}` | handle, log with context, or let it propagate |
| `debug-leftover` | warning | `console.log`, `print(` debug, `debugger`, `breakpoint()`, `dbg!`, `fmt.Println("debug` | remove, or use the project logger |
| `narration-comment` | warning | comments narrating steps: "Step 1:", "Now we...", "First, let's", "Let's" | delete, or rewrite as a *why* |
| `obvious-comment` | info | comments that restate the next line: "increment counter", "return the result", "import modules" | delete |
| `buzzword` | info | *seamless, robust, leverage, delve, cutting-edge, comprehensive, elevate, unlock the power*, etc. in comments and docs | say the concrete thing |
| `emoji-heading` | info | emoji in Markdown headings or code comments | remove unless it is the project style |
| `ts-escape-hatch` | warning | `as any`, `: any`, `@ts-ignore`, `eslint-disable` without `-- reason`; bare `# type: ignore` / `# noqa` in Python | fix the type, or suppress the specific code with a reason |
| `commented-out-code` | info | blocks of commented-out code | delete it; git remembers |

## Judgement calls (review by reading)

These need context, so the script does not flag them. Look for them in self-review:

- **Hallucinated APIs**: imports, methods or flags that do not exist in the installed version. Run the type checker and tests.
- **Duplicated helpers**: a new `formatDate` when `lib/date.ts` already has one. Search before adding.
- **Over-abstraction**: an interface, factory or strategy pattern with a single implementation and no test seam reason.
- **Defensive noise**: `if x is not None` on values that are never `None`, try/except around code that cannot raise, fallback defaults that hide bugs.
- **Tests that test nothing**: assertions on mocks only, `assert True`, snapshot tests of everything, tests that never fail when the code is broken. Break the code on purpose and check the test fails.
- **Inconsistent style**: a new naming convention, error style or folder layout that does not match the repo.
- **Scope creep**: unrelated refactors, reformatting or dependency bumps mixed into a feature PR.
- **Prose slop**: long generic PR descriptions or READMEs that could describe any project. Replace them with specifics: commands, numbers, file names.
- **Unverified claims**: "This improves performance" without a benchmark, or "fully tested" without tests.
