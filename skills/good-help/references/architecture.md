# Architecture

## Contents
- Respecting an existing architecture
- Recognising common styles
- New project defaults
- Boundaries and dependencies
- Architecture Decision Records (ADRs)
- Red flags

## Respecting an existing architecture

The detector's `architecture` field is a hint. Confirm it by reading two or three representative modules end to end, for example one request from route to database.

Write down, at least for yourself:
- **Where things live**: what folder a new endpoint, component, job or migration goes in.
- **Dependency direction**: who imports whom. Do domain modules import framework code?
- **Naming**: `UserService` vs `users_service` vs `user.service.ts`, singular or plural folders, test file placement (`__tests__/`, `*_test.go`, `tests/`).
- **Error handling style**: exceptions, `Result` types, error codes, HTTP problem details.
- **How config and secrets get in**: env vars, settings module, DI container.

Then follow it. A new feature should look like it was written by the same team. If you think the convention is harmful, finish the task in the existing style and raise the concern separately with a concrete proposal.

## Recognising common styles

| Style | Signals | New code goes |
| --- | --- | --- |
| **Layered / N-tier** | `controllers/`, `services/`, `repositories/`, `models/` | one file per layer, controller → service → repository |
| **Hexagonal / Clean / Ports & Adapters** | `domain/`, `application/` or `usecases/`, `infrastructure/` or `adapters/`, `ports/` | domain stays framework-free; use case orchestrates; adapters implement ports |
| **Feature / vertical slices** | `features/<name>/` or `modules/<name>/` holding route + logic + tests together | new folder per feature; share only via an explicit `shared/` |
| **Feature-Sliced Design (front)** | `app/ shared/ entities/ features/ widgets/ pages/` | respect the layer import rule (upper layers import lower only) |
| **MVC framework** (Rails, Django, Laravel, Nest) | framework-defined folders | follow framework generators and conventions; do not fight them |
| **Monorepo** | `apps/` + `packages/`, `pnpm-workspace.yaml`, `turbo.json`, `nx.json`, Cargo/Go workspaces | shared code in a package with its own tests; apps do not import each other |

## New project defaults

Start simple and earn complexity:

- **Modular monolith first.** One deployable, split internally by business capability (`billing/`, `catalog/`) rather than by technical layer. Microservices cost a lot to run and only pay off when separate teams must deploy independently.
- **Inside each module**, keep a thin layering: transport (HTTP/CLI/queue handlers) → application (use cases) → domain (pure logic) ← infrastructure (DB, external APIs). The domain does not import the web framework or the ORM.
- **Twelve-factor basics**: config from the environment, stateless processes, logs to stdout, dev/prod parity (containers or devcontainers).
- **Typed everywhere**: TypeScript `strict`, Python type hints checked by mypy or pyright, and validation at the edges (Zod, Pydantic, Valibot).
- **Day-one tooling**: formatter, linter, type checker, test runner, pre-commit, CI, a README with run/test commands, `.env.example`, and a `docs/adr/` folder.
- **Pick boring, well-supported tech.** Choose what the team knows and has a big ecosystem. Write an ADR when you deviate.

Suggested starting layouts:

```
# API (Python/FastAPI, Node/Fastify, Go...)
src/<app>/
  <module>/
    api.py | routes.ts        # transport
    service.py | service.ts   # use cases
    models.py | domain.ts     # entities, pure logic
    repository.py             # persistence adapter
  core/                       # config, logging, db session, errors
tests/
  unit/ integration/ acceptance/
specs/
docs/adr/
```

```
# Web front (React/Next/Vue/Svelte)
src/
  app/ or pages/              # routing only, thin
  features/<feature>/         # components, hooks, api calls, tests together
  components/ui/              # design-system primitives, no business logic
  lib/                        # framework-agnostic helpers, api client
  styles/
tests/e2e/
```

## Boundaries and dependencies

- Dependencies point inward, toward the domain. Enforce the rule with tooling when possible: `import-linter` (Python), `eslint-plugin-boundaries` or `dependency-cruiser` (JS/TS), `depguard` (Go), ArchUnit (JVM).
- Communicate across modules through a public interface (`<module>/index.ts`, `__init__.py` exports, a service interface), not by reaching into internals.
- No cycles between modules.
- Shared code has to earn its place. Duplicate twice; extract on the third occurrence, when the shape is clear.

## Architecture Decision Records (ADRs)

Use an ADR for any decision that is expensive to reverse: a database, a framework, auth strategy, sync vs async, a monorepo, a new architectural style.

`docs/adr/NNNN-title.md`:

```markdown
# NNNN. Title

Date: YYYY-MM-DD
Status: proposed | accepted | superseded by NNNN

## Context
What forces are at play, and what problem are we solving?

## Decision
What we will do.

## Consequences
What becomes easier, what becomes harder, and what we will watch.
```

## Red flags

- A "utils" or "helpers" module that everything imports and that keeps growing.
- Business rules inside controllers, React components or SQL strings.
- The domain importing the ORM, HTTP framework or SDK clients.
- Two ways of doing the same thing (two HTTP clients, two state libraries, two date libraries).
- Abstractions with exactly one implementation and no test seam reason.
