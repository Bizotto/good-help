## Why

<!-- The problem or goal. Link the issue or spec: Closes #123, specs/orders/export.md -->

## What changed

<!-- Main changes as short bullets. Call out anything surprising. -->

-

## How it was verified

<!-- Exact commands and results, manual steps, screenshots. Only list what you actually ran. -->

- [ ] `<lint command>`
- [ ] `<test command>` (N passed)
- [ ] Acceptance criteria covered: <!-- AC-XXX-001, AC-XXX-002 -->

## Risk and rollback

<!-- What could break, how we would notice, how to undo it (revert, flag, down migration). -->

## Checklist

- [ ] Small and focused (one purpose; about 400 changed lines or fewer, excluding generated files)
- [ ] Self-reviewed the diff; no debug output, commented-out code or unrelated changes
- [ ] AI slop check clean (`python3 tools/slop_check.py --base origin/main`) or findings justified
- [ ] Tests added or updated, and they fail without this change
- [ ] Docs, config and migrations updated where needed
- [ ] No secrets or PII in code or logs
- [ ] UI: screenshots attached, checked with keyboard and at mobile width
- [ ] Performance-sensitive: benchmark numbers attached
