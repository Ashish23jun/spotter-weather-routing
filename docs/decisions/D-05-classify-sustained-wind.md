# D-5: Classify sustained wind; show gusts

**Status:** Accepted · **Design doc:** §5.2 Condition thresholds

## Context

The brief gives one wind threshold table. Forecasts carry both sustained wind and gusts, and gusts
are often 50% higher.

## Decision

Classify the **sustained 10 m wind speed**, the standard measure for road weather advisories. Show
gusts next to it, unclassified, for the driver's judgment.

## Consequences

- Levels match the brief's table as it is usually read.
- A gusty but otherwise calm stretch is not marked Severe; the driver still sees the gust value.
