# Working as a coding agent without producing slop

This is guidance for you, the agent, while writing code in the user's repo. Generated code gets a bad reputation for predictable reasons: it is verbose, over-defensive, generic and unverified. Avoid those and the output reads like a careful colleague wrote it.

## Before writing

- **Read before you write.** Open the files you will change and the nearest similar code. Match its style, even when you would personally do it differently.
- **Restate the goal and acceptance criteria** in a few bullet points. If something is ambiguous and expensive to get wrong, ask. If it is cheap to change later, pick the sensible default and say which one you picked.
- **Check what exists**: a helper, a component, a dependency or an endpoint may already do it. Duplicating existing utilities is one of the most common agent mistakes.

## While writing

- **Write the minimal diff.** Do not reformat untouched code, rename unrelated things or "improve" files you were not asked to change.
- **No speculative generality.** Skip config options, interfaces, factories or plugin systems for needs nobody has yet.
- **Comments say why, not what.** Delete comments that restate the code (`// increment counter`), narrate your process (`// Now we handle the edge case`) or address the user (`// You can customize this`).
- **Do not over-defend.** Validate at the boundaries, then trust types inside. Avoid `try/except Exception: pass`, defensive `None` checks on values that cannot be `None`, and fallback values that hide bugs.
- **Name things after the domain**: `invoice_total`, not `result`, `data` or `temp`.
- **No placeholders in finished work**: no `TODO: implement`, `pass`, `...`, fake data or `lorem ipsum`, unless the user asked for a stub. If you could not finish something, say so explicitly in your reply.
- **No invented APIs.** If you are not sure a function, flag or package exists in the installed version, check the lockfile, the source in `node_modules` or `site-packages`, or the docs. Hallucinated imports are a hallmark of generated code.
- **New dependencies** need a reason. Check that the package exists, is maintained and is spelled correctly, because typosquatting targets agents. Prefer the standard library or what is already installed.

## After writing

- Run the formatter, linter, type checker and the relevant tests. Read the failures, fix them, and run again.
- Run `scripts/slop_check.py` on your diff and reread every hunk as a reviewer would.
- Report honestly: what you changed, what you verified and how, and what you did not verify. "Tests pass" only if you ran them and they passed.

## Writing prose

This covers READMEs, PR descriptions, docs and commit messages.

- Lead with the point. Cut openers like "In today's fast-paced world" and closers like "In conclusion".
- Avoid filler intensifiers and buzzwords: *seamless, robust, leverage, delve, cutting-edge, game-changer, comprehensive, elevate, unlock, empower, streamline* (unless literally accurate).
- No emoji in headings, and no emoji bullet lists, unless the project already uses them.
- No "Note:" or "Important:" on every paragraph. If everything is important, nothing is.
- Prefer concrete facts (commands, numbers, file names) over adjectives.
