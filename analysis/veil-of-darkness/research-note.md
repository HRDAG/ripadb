# Research note: drivers, passengers, and the unit of analysis

2026-10-11

RIPA data has one row per *person stopped* (`DOJ_RECORD_ID` × `PERSON_NUMBER`).
For a veil-of-darkness (VoD) test, the race that matters is the race of the
person whose behavior or appearance caused the stop, which is usually the
driver. Passengers in the data complicate this. This note records (1) whether
any RIPA field can tell drivers from passengers, (2) how the RIPA Board
reports handle the problem, and (3) a proposed sensitivity analysis.

## 1. Can traffic violation type identify the driver?

The hypothesis: the regulations say the traffic violation type
(moving/equipment/non-moving) is entered only for the driver. If so, a blank
`RFS_TRAFFIC_VIOLATION_TYPE` in a multi-person traffic stop would mark a
passenger.

**The data says no.** Type is a required sub-field of reason for stop = 1
(traffic violation). It is filled for essentially every person with
`REASON_FOR_STOP = 1`, in every year: fewer than 25 exceptions per year, and
the DOJ READMEs list those as validation errors. It is almost never filled
for anyone else. Passengers usually get `REASON_FOR_STOP = 1` too, so they get
a type as well.

Evidence (ad-hoc SQL against `stops`):

- **2024 passenger flag.** Among vehicle stops (`TOS_VEHICULAR = 1`), 128.7k of
  157.9k flagged passengers (`PASSENGER_IN_VEHICLE = 1`) have reason = traffic
  violation, and all but 5 of those have a type filled. Most of the remainder
  have reason = reasonable suspicion.
- **Multi-person stops with at least one type filled:**

  | year | stops | exactly 1 person has type | all persons have type |
  |------|------:|------:|------:|
  | 2018 | 31.6k | 10.1% | 88.9% |
  | 2020 | 46.8k |  7.2% | 91.8% |
  | 2022 | 95.0k |  7.4% | 92.0% |
  | 2024 | 81.7k |  7.1% | 92.2% |

  If the field marked drivers, "exactly 1" would be close to 100%.
- **Within-stop agreement.** Type differs between persons in the same stop in
  only 3–5% of 2024 multi-person vehicle stops. Passengers inherit the driver's
  type.
- **Board confirmation.** The 2026 Board report says so directly (p. 41,
  fn. 49): "The officer would record the reason for the stop of the passengers
  as the traffic violation."

Side observations:

- **Equipment share.** Among flagged 2024 passengers with a traffic reason,
  equipment violations are about 40%, versus about 20% for non-passengers. Not
  investigated.
- **The passenger flag itself is noisy.** 65k one-person vehicle stops are
  flagged as passenger. 22.5k two-person vehicle stops have *two*
  non-passengers; some of these may be two-vehicle stops.
- **Person #1 as driver.** In 2024 multi-person vehicle stops, person #1 is a
  non-passenger 70.4k times and a flagged passenger 6.7k times (about 9%).
  This is the only check available on the `PERSON_NUMBER = 1` heuristic.

## 2. How the RIPA Board reports handle it

We reviewed all Board reports, appendices, technical reports and read-mes for
2018–2026 in `individual/RIPA-statewide/download-reports/output/`. Page
numbers below are printed page numbers.

**Unit of analysis: person-stops, called "stops."**

- **2018–2019** reports contain no stop data analysis. Collection began July
  2018.
- **2020 onward**, every count, table, benchmark and regression is one row per
  person stopped.
  - 2020 report p. 20: "RIPA defines stops as a detention and/or search of an
    individual." The "1.8 million stops" figure is also described as
    individuals stopped (p. 22; tech report Table 2.1, "N = 1,800,054"
    individuals).
  - The statutorily mandated tables read-mes (2023–2026, p. 1) note that the
    data "include both person-level (e.g. race/ethnicity) and stop-level (e.g.
    time of stop) information." The tables still count one row per person.
  - Regression specifications (search/discovery, use of force, VoD) are
    written for "an individual (i)."
  - Standard errors are clustered by **officer**, or by county in the 2026
    agency-level regression. They are never clustered by stop, so people
    stopped together are treated as independent.
  - The only analysis that uses the grouping of people within a stop is the
    2025 appendix adultification analysis (App. F1, p. 233). It compares the
    perceived ages of youth of different races "who are part of the same
    police stop incident."
  - The 2026 report (2024 data) does not use `PASSENGER_IN_VEHICLE` in any
    analysis.

**Veil of darkness.** VoD appears in the 2020, 2021 and 2022 reports. The
Board voted to discontinue it on March 30, 2022 (2023 report p. 50,
fn. 137).

- **Sample:** all "individuals stopped for traffic violations" in the
  inter-twilight window. Passengers are not excluded.
- **Stated limitations** cover vehicle vs. pedestrian stops ("the best proxy
  in RIPA data is all stops made for traffic violations"; 2021 appendices
  p. 41, 2022 appendices p. 55), street lighting, and vehicle proxies for
  race. Passengers are never mentioned.
- **Closest acknowledgment:** the 2020 report p. 28, in the limitations of the
  traffic-collision (SWITRS) benchmark only: "RIPA data does not expressly
  identify drivers; rather, it identifies persons stopped for traffic
  violations."

**Where passengers do appear:**

- **Data-quality footnotes.** Stopped people too young to drive may be
  "passengers in the vehicles they stop," or "young passengers not suspected
  of committing a violation" recorded even though they were not reportable.
  See 2021 fn. 86/92, 2023 fn. 116/126, 2024 fn. 20/31.
- **The reporting rule** (2018 report p. 14; CHP GO 100.21 and the Kern County
  Sheriff policy reprinted in the 2022 appendices): "Stops of passengers in a
  vehicle are only required to be reported if the officer engages in any
  actions with the passenger…"
- **Never discussed:** stop-level clustering, passenger race not being
  visible, passengers not being the reason for the stop, or limiting
  analyses to drivers.

**Why this matters.** Under the reporting rule, passengers in the data are a
*post-stop selected* group: people who were searched, detained, asked for ID,
and so on. Pooling them with drivers does two things. It adds people whose
race played no part in the stop decision, and it adds people whose inclusion
depends on what happened after the stop. Both affect VoD and benchmark
comparisons, and so do search and hit rates, since a passenger's presence in
the data is conditioned on an action.

How big the pool is (`REASON_FOR_STOP = 1` rows):

| year | rows with `PERSON_NUMBER > 1` | minority share, person #1 | minority share, person > 1 |
|------|------:|------:|------:|
| 2018 | 2.5% | 66.0% | 83.9% |
| 2020 | 2.4% | 68.1% | 82.7% |
| 2022 | 3.1% | 68.0% | 74.8% |
| 2024 | 2.5% | 69.0% | 75.6% |

- **By agency.** Among the 265 agencies with at least 5k traffic person-stops,
  the median share of rows with person > 1 is 3.9% and the 90th percentile is
  9.4%. 96 agencies are above 5%. The highest are Kings Co SO (24%), Shasta Co
  SO (22%) and Turlock PD (20%).
- **By light.** In the inter-twilight, place-level window, rows with person > 1
  are slightly more common after dark: 5.0% vs. 4.5% in daylight. This is raw,
  not adjusted for clock time. Pooling passengers therefore puts a disparity
  correlated with darkness into the VoD comparison. It works against the
  "fewer minorities after dark" signal, which would bias VoD toward finding no
  disparity.

## 3. Proposed sensitivity analysis

Current spec (`src/prep.py`): `REASON_FOR_STOP = 1` and `PERSON_NUMBER = 1`,
and in 2024 also `TOS_VEHICULAR = 1` and `PASSENGER_IN_VEHICLE = 0`. Refit the
per-agency VoD logits and the random-effects summary with the race of the
stop defined four ways:

- **(a) Person #1.** `PERSON_NUMBER = 1` with no passenger-flag filter. This
  is the only driver proxy available in every year.
- **(b) Stop-level.** Aggregate all persons in stops where anyone has
  `REASON_FOR_STOP = 1` to one row per `DOJ_RECORD_ID`. The race is the unique
  race if every person shares it, otherwise "mixed." Mixed stops have no
  natural place in a minority-vs-White outcome, so fit two versions:
  - **(b1)** drop mixed stops;
  - **(b2)** code a stop "minority" if any person is in the comparison group
    and nobody is White.

  Mixed stops are a small share, so the two should agree. If they don't, that
  is itself a finding.
- **(c) Non-passengers, 2024 only.** `PASSENGER_IN_VEHICLE = 0` and
  `TOS_VEHICULAR = 1`, any person number.
- **(d) All person-stops,** as in the Board reports. Standard errors need to
  be clustered by `DOJ_RECORD_ID`, or the pseudo-replicated passengers will
  overstate precision.

I agree with running this, with three adjustments:

1. **Report results per agency and by passenger intensity, not just the
   statewide pooled estimate.** Passenger rows are about 2.5% of the
   statewide sample, so the random-effects summary will probably barely move
   under any definition. A null statewide result would be misleading. The
   sensitivity is concentrated in the agencies that record many passengers,
   so compare estimates by agency, grouped by share of rows with person > 1
   (or stratified at 5% and 10%).
2. **Treat (d) as a replication of the Board's approach, not a candidate
   primary spec.** Passenger rows exist conditional on post-stop actions, so
   (d) has no clean VoD interpretation. The point of (d) is to show how much
   the Board's choice could matter.
3. **Use the 2024 data for validation.** On 2024 alone, fit (a), (c), the
   current (a ∩ c), and (b). In 2024, (c) is the closest thing we have to the
   truth (despite the flag noise noted above). The gap between (a) and (c) in
   2024 tells us how much to trust (a) for 2018–2023, where it is the only
   option. Using a common estimation sample where possible keeps sample
   composition from looking like a sensitivity effect. All definitions share
   the same lighting exclusions, place-level location filter and
   inter-twilight window.

Implementation sketch: have `prep.py` keep all `REASON_FOR_STOP = 1` rows
with `PERSON_NUMBER` and `PASSENGER_IN_VEHICLE`, plus a per-stop
`stop_race`/`mixed` column. Have `fit.py` take a `--definition` argument and
write `vod_by_agency_{definition}.csv`. A small comparison script then joins
the outputs. The current `vod_by_agency.csv` stays the primary result.

## 4. Results (2026-10-11)

Implemented as sketched: `prep.py` → `output/vod_persons.parquet` (2.02M
stops, 2.12M persons), `fit.py --definition {current,a,b1,b2,c,d}`
(`--years 2024` for the validation set), `compare.py` →
`compare_statewide.csv`, `compare_by_intensity.csv`, `compare_agency.csv`.
`make` runs everything in about 2 minutes with `-j10`.

Design choices that were not in the sketch:

- **Stop universe:** stops where person #1 has `REASON_FOR_STOP = 1`. It
  is the same for every definition. Stops where only a later person has a
  traffic reason are under 0.2% and are dropped.
- **Lighting exclusion is now stop-level:** a stop is dropped if anyone in
  it has a lighting violation (197.7k stops, up from 192k). The primary
  result is unchanged at the reported precision.
- **(b2) coding:** a stop with both White and minority persons counts as
  White.
- **Clustered SEs:** (c) and (d) cluster by `DOJ_RECORD_ID`.
- **Small shares:** multi-person stops are 3.8% of the sample, and
  mixed-race stops are 0.7%.

**Statewide (random-effects OR(dark), all traffic):**

| definition | Black vs White | Hispanic vs White | Asian vs White |
|---|---|---|---|
| current | 0.952 [0.924, 0.981] | 0.930 [0.911, 0.951] | 1.027 |
| a | 0.953 | 0.930 | 1.030 |
| b1 | 0.951 | 0.931 | 1.028 |
| b2 | 0.952 | 0.935 | 1.033 |
| d | 0.947 | 0.930 | 1.032 |
| *2024 only:* current / a / b1 / c | 0.925 / 0.930 / 0.935 / 0.921 | 0.941 / 0.947 / 0.949 / 0.942 | ~1.02 |

As expected, the statewide summary does not depend on the definition.

**By passenger intensity:**

- Within-stratum random-effects summaries also agree across definitions to
  about ±0.02. The ≥10% stratum is small: 6 agencies for Black, 19–23 for
  Hispanic.
- The per-agency spread does grow with intensity. For |log OR(d) − log
  OR(a)| on all-traffic fits:

  | intensity | agency fits | median | share > 0.05 |
  |---|---:|---:|---:|
  | < 5% | 272 | 0.017 | 13% |
  | 5–10% | 109 | 0.029 | 28% |
  | ≥ 10% | 30 | 0.042 | 47% |

- The largest shifts are in both directions, not a systematic
  attenuation. For Hispanic vs White:
  - Turlock PD, 22% person > 1: 0.87 → 1.00, so pooling passengers erases
    the effect.
  - Hollister PD: 1.33 → 1.06.
  - South Gate PD: 0.88 → 0.71.
  - Delano PD: 0.64 → 0.79.

  So the Board's approach (d) mostly adds per-agency noise, but it can
  flip individual agency conclusions.
- Definitions also change which agencies pass the `MIN_STOPS`/`MIN_CELL`
  thresholds. Shasta Co SO, Redlands PD and others enter only under (d).

**2024 validation (c ≈ truth):**

- `current` (a ∩ c) tracks (c) more closely than (a) alone. Per-agency
  median |Δ log OR| is 0.012 for `current` and 0.026 for (a); 90th
  percentiles are 0.037 and 0.072.
- So the passenger flag adds information beyond person #1, and keeping
  `current` as the primary spec is justified.
- For 2018–2023, where (a) is the only option, expect per-agency error of
  roughly ±0.03 on the log-OR scale (±0.07 at the 90th percentile). That
  is negligible next to most agency SEs.
- One outlier: Downey PD Hispanic, a 1.71 → 2.53 gap between (c) and (a).
  It needs a look; ORs above 2 are implausible on their face.

**Conclusion:**

- The statewide VoD finding (Black ≈ 0.95, Hispanic ≈ 0.93) holds under
  every driver definition, including the Board's all-person-stops
  approach.
- Agency-level results in high-passenger agencies (≥ 5% of rows with
  person > 1) should be reported with the (a)/(b1) range, not a single
  estimate.
- `vod_by_agency.csv` (= `current`) remains primary.

**Numerical fix (2026-12-01).** The original fits had two problems, and the
statewide and intensity tables above now use the corrected ones:

- **Singular spline.** `cr(stop_minute, df=6)` is collinear with the
  intercept, so every design matrix was rank-deficient. Now a centered
  spline with `df=5`, which spans the same model.
- **Separation.** Places or years where every stop has the same outcome have
  infinite fixed effects. Those rows are now dropped before fitting (`n_fit`
  in the outputs); they carry no information about `dark`.

In the primary spec, 124 of 720 fits had not converged. All 726 now do,
including 6 that had failed outright. Estimates that existed before moved by
less than 0.001 on the log-OR scale. The clustered SEs in (c) and (d) were
materially wrong, usually too large: they changed by more than 1% in 393 of
757 (d) fits and 89 of 193 (c) fits.

## 5. Next step: Board-style replication, clustered by stop

Definition (d) already fits all traffic person-stops with SEs clustered by
`DOJ_RECORD_ID`. That is the Board's unit of analysis with the
pseudo-replication fixed. But (d) inherits our sample restrictions, so it
isolates only the unit-of-analysis choice. A fuller replication, (e), would
relax those restrictions toward the Board's sample, then compare against
(d) and `current`:

- **Universe:** every person with `REASON_FOR_STOP = 1`, whether or not
  person #1 is a traffic stop. This adds the <0.2% of stops where only a
  later person is.
- **Lighting violations kept.** The Board did not exclude them. Fit with
  and without, to separate this from the passenger effect.
- **Location precision:** the Board did not restrict to place-level
  locations. Optionally add county-centroid stops (`match_method` county/
  fallback) as a further variant. Expect attenuation, from noisier sun
  times rather than from passengers.
- **Model:** keep our per-agency logit + random-effects meta, so that only
  the sample changes. Check the Board's specification (2020–2022
  reports/appendices: time controls, fixed effects, officer clustering)
  before claiming exact replication. Its SEs cluster by officer, which
  the statewide data does not identify, so stop clustering is the closest
  available.
- **Clustering alternatives:** statsmodels cluster-robust SEs (current
  `fit_one(..., cluster=True)`). As a check, try a GEE with an
  exchangeable working correlation within stop
  (`smf.gee(..., groups=doj_record_id, family=Binomial())`). With ~1.05
  persons per stop the two should agree. Both tell us whether clustering
  matters, versus point estimates moving because passengers are
  post-stop selected.

Implementation:
- In `prep.py`, change the universe filter to "any person has
  `REASON_FOR_STOP = 1`." Keep a `person1_traffic` flag so the existing
  definitions can reproduce the current universe.
- Optionally pass `match_method` through.
- In `fit.py`, add `e` (and `e_lit`, keeping lighting violations) to
  `DEFINITIONS` and `CLUSTERED`.
- In `Makefile`, add `e` to `DEFS`. `compare.py` needs no changes.
