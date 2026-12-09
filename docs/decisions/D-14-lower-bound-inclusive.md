# D-14: Thresholds include their lower bound

**Status:** Accepted · **Design doc:** §5.2 Condition thresholds

## Context

The brief's threshold table overlaps at its boundaries: 0.25 in/hr of rain appears under both
Moderate and High.

## Decision

Every interval **includes its lower bound and excludes its upper bound**, except where the brief
says strictly greater (`>`), as for No Travel rain above 1.00 in/hr.

## Consequences

- Every value has exactly one level, and each boundary has a unit test on both sides.
