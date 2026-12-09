# D-20: A 429 fails fast

**Status:** Accepted · **Design doc:** §7.2 Reliability

## Context

The free providers limit per minute. Retrying a 429 a few seconds later spends more of the same
quota and makes the user wait for an error anyway.

## Decision

Retry a 429 only when `Retry-After` is 2 s or less. Otherwise answer at once with `503
UPSTREAM_RATE_LIMITED` and a `Retry-After` header; the app says when to try again.

## Consequences

- Errors arrive in milliseconds, not after a chain of retries.
- Connection errors and 5xx responses still get two retries with backoff.
