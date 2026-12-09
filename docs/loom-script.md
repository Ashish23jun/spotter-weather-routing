# Loom walkthrough script

About **6 minutes**. The brief scores logic and the map at 40% each, so most of the time goes
to those two; code and docs get the last two minutes.

## Before recording

- Open the hosted app once a few minutes ahead: the free Render tier sleeps, and the first
  request takes about 50 s to wake it.
- Plan both trips below once, so their routes and forecasts are cached and load in about a
  second on camera.
- Browser at 1280 × 800 or larger, units on **mi · lb**, Positron style.
- Have open in the editor: `apps/api/src/modules/risk/rules.py`,
  `apps/api/tests/unit/risk/test_rules.py`, `apps/api/src/modules/risk/recommend.py`,
  `docs/DESIGN.md` (§5 and §22).
- Weather changes daily. Rehearse with that day's forecast and adjust the lines marked
  _(today)_ to what the screen shows.

## 1. The problem (0:00 – 0:30)

> "This is a weather-aware truck router. A driver gives an origin, a destination, a departure
> time and the load, and gets three truck routes, the weather each one will meet at the hour
> the truck gets there, and a recommendation with its reason. It's React and Django, with no
> API keys: every data source is free."

## 2. Plan a trip (0:30 – 1:45)

**Chicago → Denver, 38,000 lb, leaving tomorrow morning, checkpoints every 25 mi.**

1. Type "Chicago" and pick it from the suggestions; same for "Denver". Point out the green dot:
   a place is resolved before the plan is sent.
2. Enter the load and departure, press **Plan routes**.
3. Read the **verdict and reason** aloud.
   > "The reason is the first rule that separated the winner from the runner-up. Here it's
   > _(today)_ …. The ranking is: fewest No Travel miles, then Severe, then High, then average
   > risk, then time. Every number it compares is on screen, so you can check it."
4. Show the **route cards**: distance, driving time, total time with rest, arrival, the risk
   bar and the worst checkpoint.
   > "Total time includes Hours of Service rest. Over 1,000 miles that's a ten-hour rest, and
   > without it every later ETA, and so every forecast, would be wrong by ten hours."

## 3. The map (1:45 – 3:15)

1. Click route B on the map, then its card: the selection follows both ways. Hover a
   checkpoint for its tooltip; click it for the full popup.
2. In the **checkpoint table**, click a mile number: the map flies there. Point out the break
   and rest rows between checkpoints.
3. Press **play** on the timeline.
   > "Hour 0 is the departure. The truck moves along the route at its real pace, stops for its
   > break and its rest, and the bar is marked where it arrives."
4. Turn on the **heatmap** and scrub the slider back and forth quickly.
   > "This is the risk index around all three routes for 48 hours. Scrubbing never calls the
   > network: there's one heatmap layer per hour, and the slider only cross-fades their
   > opacity, so it redraws in the same frame."
5. Switch the map style to **Dark**, then back: overlays and the slider position stay.

## 4. When it isn't clear (3:15 – 4:00)

Pick whichever of these the day's weather allows:

- **A stormy corridor** _(today)_: plan through it and show the CAUTION or SEVERE banner, the
  coloured stretches and the "Watch the next 48 hours" button, which plays the heatmap so the
  driver can see when it clears.
- **The load rule** (works any day): open `test_rules.py` and show the boundary rows:
  > "At 45 to 54 mph of wind, 30,000 lb stays Severe and 30,001 lb becomes No Travel. The
  > brief's table overlaps at its edges; we include each lower bound and round to the displayed
  > precision before classifying, so a label never contradicts the number next to it. In real
  > crosswinds light trailers are the risky ones; we apply the brief as written and say so in
  > the docs."

## 5. Anywhere, any screen (4:00 – 4:40)

1. Switch to **km · kg**: every distance, speed, rate and weight converts; nothing is
   re-requested.
2. Plan **Pune → Mumbai** quickly: EU or US rest rules are chosen by the origin, and outside
   them the plan says which rules it assumed.
3. Narrow the window to phone width: the form screen, then the full-screen map with the
   pull-up sheet.

## 6. The code (4:40 – 5:50)

1. `rules.py`: "The rules are pure functions: no Django, no I/O. DESIGN.md §5 is the
   specification, one-to-one."
2. `recommend.py`: the ranking key, compared at displayed precision.
3. The layers: thin DRF views → `trips.service` orchestrates → providers behind interfaces with
   timeouts, retries, caching and fallbacks (Valhalla → OSRM; Photon → Open-Meteo geocoding).
4. The contract: the OpenAPI schema generates the TypeScript types; CI fails if they drift.
5. GitHub Actions: lint, strict types, tests, build and dependency audit on every push.

## 7. Close (5:50 – 6:10)

> "The design doc has the rules, the API contract and every decision with its reason, and each
> decision has its own record. It runs as one Docker container on Render. Thanks for
> watching."
