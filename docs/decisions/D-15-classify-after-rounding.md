# D-15: Classify values after rounding to the displayed precision

**Status:** Accepted · **Design doc:** §5.2 Condition thresholds

## Context

A forecast of 34.96 mph is displayed as "35.0 mph". Classified unrounded it is Moderate, which
contradicts the High threshold printed next to it.

## Decision

Round wind to 0.1 mph and rain and snow to 0.01 in/hr **before** classifying.

## Consequences

- What the user sees always matches its label.
