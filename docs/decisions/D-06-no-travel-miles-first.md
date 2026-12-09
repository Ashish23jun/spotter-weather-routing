# D-6: Rank by No Travel miles first

**Status:** Accepted · **Design doc:** §6.5 Route recommendation

## Context

The brief ranks routes by Severe miles, then High miles, then average risk and time. Read literally,
a route with No Travel stretches and few Severe miles would beat a route with only Severe ones.

## Decision

Add **No Travel miles** as rule 0 of the ranking, before Severe miles.

## Consequences

- A route the brief itself calls undrivable can never be recommended over a drivable one.
- The reason text names it when it decides ("0 No Travel miles vs 12.5 on Route B").
