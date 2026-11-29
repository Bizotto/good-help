# Backend

## Contents
- API design
- Validation and errors
- Data and persistence
- Security
- Reliability
- Observability
- Testing the backend
- Performance

## API design

- **Contract first** for anything consumed by another team or client: OpenAPI for REST, `.proto` for gRPC, a schema for GraphQL. Generate types or clients from the contract instead of hand-writing both sides.
- Resource-oriented URLs (`/orders/{id}/items`), plural nouns, HTTP verbs with their real semantics. `GET` is safe, while `PUT` and `DELETE` are idempotent.
- Use the correct status codes: 201 with `Location` on create, 204 for empty success, 400 for malformed input, 401 vs 403, 404, 409 for conflicts, 422 for validation errors, 429 when rate limited.
- Paginate every list endpoint from day one. Use cursors for large or changing datasets.
- Version deliberately (`/v1` or a header), and make additive changes the default. Removing or renaming a field is a breaking change.
- Support idempotency keys on non-idempotent operations that clients may retry (payments, orders).

## Validation and errors

- Validate at the boundary with a schema library (Pydantic, Zod, class-validator, go-playground/validator), then pass typed, trusted objects inward.
- Return errors in one consistent shape, ideally RFC 9457 Problem Details: `type`, `title`, `status`, `detail`, plus field errors.
- Separate expected errors (validation, not found, conflict), which are mapped to 4xx, from unexpected ones, which are logged with context and returned as a generic 500 without stack traces or SQL.
- Do not swallow exceptions. Catch only what you can handle, and re-raise or wrap the rest with context.

## Data and persistence

- Run every schema change as a versioned migration (Alembic, Prisma Migrate, Flyway, golang-migrate, Rails). Never hand-edit production schemas.
- Use expand/contract for zero-downtime changes: add the column, backfill, switch the reads, then drop the old column in a later deploy.
- Use parameterised queries or a query builder. Never build SQL with string interpolation.
- Index the columns you filter, join and sort on. Check `EXPLAIN` for slow queries. Watch for N+1 queries in ORMs (eager loading, dataloaders).
- Keep transactions short, and do not call external services inside them. For reliable side effects, use the transactional outbox pattern.
- Use money as integer minor units or decimal, never float. Store timestamps in UTC with the time zone.

## Security

Base it on the OWASP Top 10 and the OWASP API Security Top 10:

- **AuthN**: use a proven library or provider (OIDC/OAuth 2.1, passkeys/WebAuthn). Never roll your own crypto or password hashing. Use argon2id or bcrypt.
- **AuthZ**: check object-level access on every request (`order.owner_id == user.id`). Broken object-level authorization is the most common API vulnerability. Deny by default.
- **Secrets** come from the environment or a secret manager, never from the repo. A scanner like gitleaks runs in pre-commit and in CI.
- **Input**: validate type, length and range. Encode output for its context. Limit upload size and type.
- **Transport**: HTTPS only, HSTS, secure/HttpOnly/SameSite cookies, and a strict CORS allowlist.
- **Dependencies**: keep them updated (Dependabot or Renovate), keep a lockfile, and audit them in CI (`npm audit`, `pip-audit`, `govulncheck`, `cargo audit`).
- Rate-limit authentication and other expensive endpoints.

## Reliability

- Set timeouts on every outbound call. Retry with exponential backoff and jitter, and only for idempotent operations. Add circuit breakers for flaky dependencies.
- Give long or heavy work to a background job queue, and make jobs idempotent, because they will run twice eventually.
- Provide health endpoints: liveness (the process is up) and readiness (the dependencies are reachable).
- Handle shutdown gracefully: stop accepting work, drain in-flight requests, then exit.
- Use feature flags to decouple deploy from release.

## Observability

- Write structured JSON logs with a request or trace id on every line. Never log secrets, tokens or full PII.
- Use OpenTelemetry for traces and metrics, so the vendor stays swappable.
- Track the RED metrics per endpoint (rate, errors, duration) and the USE metrics for resources.
- Alert on symptoms users feel (error rate, latency SLOs), not on every internal blip.

## Testing the backend

- **Unit tests**: pure domain logic, with no I/O. They should be fast and many.
- **Integration tests**: against real dependencies in containers (Testcontainers, docker compose services in CI). Mocked databases hide real bugs.
- **Contract tests**: when other services consume your API (Pact, or schema validation against OpenAPI with Schemathesis or Dredd).
- **Acceptance tests**: one per acceptance criterion in the spec, through the public API.
- Build test data with factories or builders, not shared fixtures that every test mutates.

## Performance

- Measure before optimising. Add a benchmark (see `ci-benchmarks.md`) for hot paths so regressions are caught in CI.
- Cache with an explicit invalidation story and a TTL. Cache at the edge or HTTP level first (`ETag`, `Cache-Control`).
- Stream large responses. Paginate. Avoid loading whole tables into memory.
