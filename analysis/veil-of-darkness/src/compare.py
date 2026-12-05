"""Compare veil-of-darkness estimates across driver definitions
(research-note.md, sec. 3).

Inputs are fit.py outputs, one per definition (all years) plus a 2024-only
set. Writes
  - statewide: random-effects summary per definition x comparison x subset
  - by_intensity: agencies grouped by passenger intensity (share of the
    agency's traffic person-rows with PERSON_NUMBER > 1, all years), with a
    random-effects summary per group and the median per-agency shift in
    log-OR relative to the reference definition (fitted on the same
    agencies)
  - agency: wide per-agency table of OR(dark) by definition
Reference definition is "a" (person #1) for the all-years set and "c"
(2024 non-passengers, the closest to truth) for the 2024 set.
"""

import argparse
import re
from pathlib import Path

import numpy as np
import polars as pl

from fit import meta, primary_universe

INTENSITY_BREAKS = [0.05, 0.10]
INTENSITY_LABELS = ["<5%", "5-10%", ">=10%"]
KEYS = ["comparison", "subset"]


def load(paths):
    frames = []
    for p in paths:
        m = re.match(r"vod_by_agency_(\w+?)(_2024)?\.csv$", Path(p).name)
        frames.append(pl.read_csv(p, infer_schema_length=None).with_columns(
            pl.lit("2024" if m.group(2) else "all").alias("years"),
        ).select("years", "definition", *KEYS, "agency_ori", "agency_name", "n", "n_dark",
                 "minority_share_light", "minority_share_dark", "coef_dark", "se_dark",
                 "or_dark", "or_lo", "or_hi", "tau", "n_agencies"))
    return pl.concat(frames, how="diagonal_relaxed")


def intensity(persons_path):
    p = pl.read_parquet(persons_path, columns=[
        "agency_ori", "data_year", "person_number", "reason_for_stop", "stop_night_visible",
        "period", "place_level", "person1_traffic"])
    p = primary_universe(p).filter(pl.col("reason_for_stop") == 1)
    out = []
    for years, d in [("all", p), ("2024", p.filter(pl.col("data_year") == 2024))]:
        out.append(d.group_by("agency_ori").agg(
            (pl.col("person_number") > 1).mean().alias("share_person_gt1"),
        ).with_columns(pl.lit(years).alias("years")))
    return pl.concat(out).with_columns(
        pl.col("share_person_gt1").cut(INTENSITY_BREAKS, labels=INTENSITY_LABELS, left_closed=True)
        .cast(pl.String).alias("intensity"))


def by_intensity(agency, ref):
    rows = []
    for (years, defn, comp, subset, grp), g in agency.group_by(
            "years", "definition", *KEYS, "intensity"):
        g = g.filter(pl.col("coef_dark").is_not_null())
        if len(g) < 2:
            continue
        r = ref[years]
        paired = g.join(
            agency.filter(pl.col("years") == years, pl.col("definition") == r,
                          pl.col("coef_dark").is_not_null())
            .select(*KEYS, "agency_ori", pl.col("coef_dark").alias("coef_ref")),
            on=[*KEYS, "agency_ori"])
        m = meta(g.select("coef_dark", "se_dark").to_dicts())
        rows.append({
            "years": years, "definition": defn, "comparison": comp, "subset": subset,
            "intensity": grp, "reference": r, **m,
            "median_shift_vs_ref": float(np.median(paired["coef_dark"] - paired["coef_ref"]))
            if len(paired) else None,
            "n_paired": len(paired),
        })
    return pl.DataFrame(rows).sort("years", *KEYS, "intensity", "definition")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fits", nargs="+", required=True)
    parser.add_argument("--persons", required=True)
    parser.add_argument("--statewide", required=True)
    parser.add_argument("--by-intensity", required=True)
    parser.add_argument("--agency", required=True)
    args = parser.parse_args()

    fits = load(args.fits)
    statewide = fits.filter(pl.col("agency_ori") == "ALL").select(
        "years", "definition", *KEYS, "n", "minority_share_light", "minority_share_dark",
        "or_dark", "or_lo", "or_hi", "tau", "n_agencies").sort("years", *KEYS, "definition")
    statewide.write_csv(args.statewide)

    agency = fits.filter(pl.col("agency_ori") != "ALL").join(
        intensity(args.persons), on=["years", "agency_ori"], how="left")
    ref = {"all": "a", "2024": "c"}
    by_intensity(agency, ref).write_csv(args.by_intensity)

    agency.filter(pl.col("or_dark").is_not_null()).pivot(
        on="definition", index=["years", *KEYS, "agency_ori", "agency_name",
                                "share_person_gt1", "intensity"],
        values="or_dark",
    ).sort("years", *KEYS, "share_person_gt1", descending=[False, False, False, True]).write_csv(args.agency)

    with pl.Config(tbl_rows=200, tbl_cols=20, float_precision=3, tbl_width_chars=200):
        print(statewide.filter(pl.col("subset") == "all_traffic").drop("subset"))


if __name__ == "__main__":
    main()
