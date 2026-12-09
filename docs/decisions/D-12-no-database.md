# D-12: No database, no Celery, no authentication

**Status:** Accepted · **Design doc:** §2 Goals and non-goals, §8 Architecture

## Context

A plan is computed from live data on each request in a few seconds. Nothing has to be saved, shared
or run later.

## Decision

Run without a database, task queue or user accounts. Caching uses Django's cache framework: in
memory by default, Redis when `REDIS_URL` is set.

## Consequences

- One stateless container deploys anywhere and scales by adding workers.
- No migrations, no empty tables, no unused infrastructure to explain.
- Saved trips or history would need a database; they are out of scope.
