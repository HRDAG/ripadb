"""Per-agency veil-of-darkness logistic regressions.

For each agency, comparison (minority group vs White drivers), and stop
subset, fit

    logit P(minority | stopped) = b * dark + ns(stop_minute, 5) + year + place

on the inter-twilight sample, excluding violations only observable after
dark (lighting equipment; see prep.py). Time-of-day spline absorbs clock-time
variation in who is on the road; `dark` is identified by the same clock
time being light on some dates and dark on others. b < 0 (OR < 1) means
minority drivers make up a smaller share of stops when race is harder to
see, i.e. evidence of daytime disparate stopping. Statewide row (agency_ori
"ALL"): DerSimonian-Laird random-effects summary of the converged agency
estimates, with tau = between-agency SD of the log-OR.

Places and years where every stop has the same outcome are dropped before
fitting: their fixed effect is infinite (separation) and they carry no
information about `dark`. `n` and the shares describe the full sample;
`n_fit` is the number of rows the model used.

--definition picks whose race stands for the stop (research-note.md, sec. 3):
  current  person #1; in 2024 also vehicular and not flagged passenger
           (primary spec)
  a        person #1, no passenger filter (only driver proxy in all years)
  b1       stop-level: one row per stop, race shared by all persons;
           mixed-race stops dropped
  b2       stop-level: "minority" if anyone is in the comparison group and
           nobody is White, "White" if anyone is White (mixed W/minority
           stops count as White)
  c        every vehicular, non-passenger traffic person (2024 only)
  d        every traffic person-stop, as in the Board reports
Definitions with several rows per stop (c, d) cluster SEs by stop. All
share prep.py's stop universe and the stop-level lighting exclusion.
"""

import argparse
import warnings

import numpy as np
import pandas as pd
import polars as pl
import statsmodels.formula.api as smf

COMPARISONS = {"black_white": 2, "hispanic_white": 3, "asian_white": 1}
WHITE = 7
SUBSETS = {
    "all_traffic": None,
    "moving": 1,
    "equipment": 2,
}
SPLINE_DF = 5  # centered, so not collinear with the intercept
MIN_STOPS = 500
MIN_CELL = 30   # minimum minority stops in each of light and dark
MIN_LEVEL = 50  # stops needed for a place to get its own FE
MAX_LEVELS = 30  # cap on place FEs (CHP, sheriffs span hundreds of places)
DEFINITIONS = ["current", "a", "b1", "b2", "c", "d"]
CLUSTERED = {"c", "d"}
RACE_FLAGS = {code: f"any_{code}" for code in [*COMPARISONS.values(), WHITE]}


def analysis_frame(persons, definition):
    """Rows for one definition: persons, or stops for b1/b2."""
    traffic = pl.col("reason_for_stop") == 1
    if definition == "current":
        return persons.filter(
            pl.col("person_number") == 1,
            pl.col("tos_vehicular").fill_null(1) == 1,
            pl.col("passenger").fill_null(0) == 0,
        )
    if definition == "a":
        return persons.filter(pl.col("person_number") == 1)
    if definition == "c":
        return persons.filter(
            pl.col("data_year") == 2024, traffic,
            pl.col("tos_vehicular") == 1, pl.col("passenger") == 0,
        )
    if definition == "d":
        return persons.filter(traffic)
    # b1/b2: stop attributes from person #1, race flags from everyone
    flags = persons.group_by("doj_record_id").agg(
        pl.col("rae_full").n_unique().alias("n_races"),
        *[(pl.col("rae_full") == code).any().alias(name) for code, name in RACE_FLAGS.items()],
    )
    return persons.filter(pl.col("person_number") == 1).join(flags, on="doj_record_id")


def comparison_frame(df, definition, code):
    """Restrict to the comparison's rows and code `minority` (vs White)."""
    if definition in ("b1", "b2"):
        mine, white = pl.col(RACE_FLAGS[code]), pl.col(RACE_FLAGS[WHITE])
        if definition == "b1":
            return df.filter(pl.col("n_races") == 1, mine | white).with_columns(
                mine.cast(pl.Int8).alias("minority"))
        return df.filter(mine | white).with_columns(
            (mine & ~white).cast(pl.Int8).alias("minority"))
    return df.filter(pl.col("rae_full").is_in([code, WHITE])).with_columns(
        (pl.col("rae_full") == code).cast(pl.Int8).alias("minority"))


def lump(s, min_n, max_levels):
    counts = s.value_counts(sort=True).head(max_levels)
    keep = set(counts.filter(pl.col("count") >= min_n)[s.name])
    return s.map_elements(lambda v: v if v in keep else "_other", return_dtype=pl.String)


def drop_separated(df, factors):
    """Drop factor levels with no outcome variation, until none remain."""
    while True:
        n = len(df)
        for f in factors:
            df = df.filter(pl.col("minority").n_unique().over(f) > 1)
        if len(df) == n:
            return df


def fit_one(df, fe, cluster=False):
    df = drop_separated(df, ["data_year", fe])
    if df["dark"].n_unique() < 2:
        raise ValueError("no light/dark variation after dropping separated levels")
    rhs = f"dark + cr(stop_minute, df={SPLINE_DF}, constraints='center')"
    if df["data_year"].n_unique() > 1:
        rhs += " + C(data_year)"
    if df[fe].n_unique() > 1:
        rhs += f" + C({fe})"
    pdf = pd.DataFrame({
        c: df[c].to_numpy() for c in ["minority", "dark", "stop_minute", "data_year", fe]
    })
    pdf["dark"] = pdf["dark"].astype(int)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = smf.logit(f"minority ~ {rhs}", data=pdf)
        if cluster:
            groups = df["doj_record_id"].cast(pl.Categorical).to_physical().to_numpy()
            res = model.fit(disp=0, maxiter=200, cov_type="cluster", cov_kwds={"groups": groups})
        else:
            res = model.fit(disp=0, maxiter=200)
    b, se = res.params["dark"], res.bse["dark"]
    return {
        "n_fit": len(df),
        "coef_dark": b, "se_dark": se, "or_dark": np.exp(b),
        "or_lo": np.exp(b - 1.96 * se), "or_hi": np.exp(b + 1.96 * se),
        "p_dark": res.pvalues["dark"], "converged": res.mle_retvals["converged"],
    }


def meta(rows):
    """DerSimonian-Laird random-effects summary of per-agency log-ORs."""
    b = np.array([r["coef_dark"] for r in rows])
    v = np.array([r["se_dark"] ** 2 for r in rows])
    w = 1 / v
    fixed = (w * b).sum() / w.sum()
    q = (w * (b - fixed) ** 2).sum()
    tau2 = max(0.0, (q - (len(b) - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
    w = 1 / (v + tau2)
    est, se = (w * b).sum() / w.sum(), np.sqrt(1 / w.sum())
    return {
        "coef_dark": est, "se_dark": se, "or_dark": np.exp(est),
        "or_lo": np.exp(est - 1.96 * se), "or_hi": np.exp(est + 1.96 * se),
        "tau": np.sqrt(tau2), "n_agencies": len(b),
    }


def describe(df):
    light = df.filter(~pl.col("dark"))
    dark = df.filter(pl.col("dark"))
    return {
        "n": len(df),
        "n_minority": int(df["minority"].sum()),
        "n_dark": len(dark),
        "minority_share_light": light["minority"].mean(),
        "minority_share_dark": dark["minority"].mean(),
        "min_cell": min(int(light["minority"].sum()), int(dark["minority"].sum())),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--definition", choices=DEFINITIONS, default="current")
    parser.add_argument("--years", type=int, nargs="+", help="restrict to these data years")
    args = parser.parse_args()

    persons = pl.read_parquet(args.input)
    if args.years:
        persons = persons.filter(pl.col("data_year").is_in(args.years))
    lighting = persons.filter(pl.col("stop_night_visible"))["doj_record_id"].n_unique()
    print(f"dropping {lighting:,} stops with a night-visible (lighting) violation")
    sample = analysis_frame(persons.filter(~pl.col("stop_night_visible")), args.definition)
    print(f"definition {args.definition}: {len(sample):,} rows, {sample['doj_record_id'].n_unique():,} stops")
    names = (
        sample.group_by("agency_ori", "agency_name").len()
        .sort("len", descending=True).unique("agency_ori", keep="first")
        .select("agency_ori", "agency_name")
    )

    rows = []
    for comp, code in COMPARISONS.items():
        for subset, vtype in SUBSETS.items():
            d = comparison_frame(sample, args.definition, code)
            if vtype is not None:
                d = d.filter(pl.col("violation_type") == vtype)

            fitted = []
            for (ori,), g in d.group_by("agency_ori"):
                if len(g) < MIN_STOPS:
                    continue
                g = g.with_columns(lump(g["sun_geoid"], MIN_LEVEL, MAX_LEVELS).alias("fe"))
                row = {"agency_ori": ori, "comparison": comp, "subset": subset, **describe(g)}
                if row["min_cell"] >= MIN_CELL:
                    try:
                        row |= fit_one(g, "fe", cluster=args.definition in CLUSTERED)
                        if row["converged"]:
                            fitted.append(row)
                    except (np.linalg.LinAlgError, ValueError) as e:  # singular, no variation
                        row["error"] = str(e)[:100]
                rows.append(row)
            rows.append({"agency_ori": "ALL", "comparison": comp, "subset": subset,
                         **describe(d), **meta(fitted)})
            print(f"{comp} / {subset}: {len(fitted)} agencies fitted, "
                  f"{sum(r.get('converged') is False for r in rows if (r['comparison'], r['subset']) == (comp, subset))} not converged")

    out = (
        pl.DataFrame(rows, infer_schema_length=None)
        .join(names, on="agency_ori", how="left")
        .with_columns(
            pl.lit(args.definition).alias("definition"),
            pl.when(pl.col("agency_ori") == "ALL").then(pl.lit("Statewide (random-effects meta-analysis)"))
            .otherwise(pl.col("agency_name")).alias("agency_name")
        )
        .sort("comparison", "subset", "n", descending=[False, False, True])
    )
    out.write_csv(args.output)


if __name__ == "__main__":
    main()
