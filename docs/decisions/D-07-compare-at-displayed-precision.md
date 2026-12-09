# D-7: Compare average risk at the displayed precision

**Status:** Accepted · **Design doc:** §6.5 Route recommendation

## Context

Average risk is a float. Compared exactly, 0.512 beats 0.514 even when the other route is hours
faster, and the user, who sees 0.51 for both, cannot tell why.

## Decision

Compare average risk **rounded to 0.01**, as it is displayed; ties go on to travel time. Mileages
compare at 0.1 mi, also as displayed.

## Consequences

- A difference too small to show never outweighs travel time.
- Anyone can check the ranking from the numbers on screen.
