# Feature: <name>

- Status: draft | approved | implemented
- Owner: <name>
- Issue: <link>

## Problem

<!-- Who has what problem, and why it matters now. One paragraph. -->

## Goals

- <!-- outcome, not implementation -->

## Out of scope

- <!-- what this spec deliberately does not cover -->

## Acceptance criteria

Each criterion has a stable id. Every id must be referenced by at least one automated test
(see `tools/spec_coverage.py`). Replace AREA with a short area name, e.g. ORDERS.

- **AC-AREA-001**: Given <context>, when <action>, then <observable outcome>.
- **AC-AREA-002**: Given <invalid input>, when <action>, then <error outcome>.
- **AC-AREA-003**: Given <user without permission>, when <action>, then <403 / hidden>.

## Non-functional requirements

- **AC-AREA-010**: <operation> p95 latency under <N> ms at <load> (verified by benchmark).

## Design notes

<!-- API shape, data model changes, UI sketch, alternatives considered. Link an ADR for big decisions. -->

## Open questions

- <!-- resolve before status: approved -->
