# D-9: ETAs include Hours of Service rest

**Status:** Accepted (extended by D-11) · **Design doc:** §6.3 Hours of Service model

## Context

Without rest stops, the ETA at the far end of a 2,000-mile trip is off by more than 20 hours, so the
app would read the forecast for the wrong time.

## Decision

Model the FMCSA property-carrier rules: at most 11 h driving, a 30-minute break after 8 h, then 10 h
off duty. The driver starts fresh. The 14 h window and the 70 h/8-day cycle cannot bind on these
trips and are not modeled. A form switch turns rest off (a team driver, for example).

## Consequences

- Breaks and rests appear on the map and in the checkpoint table, and they move every later ETA.
- D-11 later made the rules follow the region where the trip starts.
