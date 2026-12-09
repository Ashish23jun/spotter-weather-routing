# D-16: Apply the load rules as written

**Status:** Accepted · **Design doc:** §5.3 Load rules

## Context

The brief raises wind risk for **heavy** loads. In real crosswinds, empty or light trailers are the
ones most likely to blow over.

## Decision

Implement the brief exactly: above 30,000 lb in 45–54 mph wind is No Travel, above 40,000 lb in
35–44 mph wind is Severe, with strict boundaries. Flag the physics in the README and the design doc.

## Consequences

- The grading logic matches the brief one-to-one.
- The discrepancy is documented as a domain note, not silently "fixed".
