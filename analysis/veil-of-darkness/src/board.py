"""Replicate the RIPA Board's veil-of-darkness regressions (2021 report App.
B.3/C.3, 2019 data; 2022 report App. C.3/D.3, 2020 data) and see which of its
choices matter.

Board specification: linear probability model of minority (vs White) on
dark, over every person stopped for a traffic violation, not in response to
a call for service, in the morning or evening inter-twilight window. Fixed
effects for 15-minute bins from the start of each window, day of week, month,
and officer; SEs clustered by officer.

Known differences here, forced by the public data: there are no officer IDs,
so agency fixed effects replace officer ones (pooled fits only) and SEs are
clustered by stop. Locations are city or county centroids, not geocoded
addresses.

Variants each change one thing about "board":
  board        as above
  no_month     without month fixed effects (cf. current_no_month in fit.py)
  drivers      person #1 only
  no_lighting  drop stops with a lighting violation
  place_only   drop county-centroid locations
  evening      evening window only
  ours_sample  drivers + no_lighting + place_only + evening
  place_fe     place (sun_geoid) fixed effects instead of agency
"""

import argparse

import numpy as np
import polars as pl
import yaml
from scipy import sparse

GROUPS = {"asian": 1, "black": 2, "hispanic": 3}
WHITE = 7
CHP = "CA0349902"
BIN_MINUTES = 15
BASE_FE = ["time_bin", "weekday", "month"]

DRIVERS = pl.col("person_number") == 1
NO_LIGHTING = ~pl.col("stop_night_visible")
PLACE_ONLY = pl.col("place_level")
EVENING = pl.col("period") == "evening"
# name: (extra sample filters, fixed effects)
VARIANTS = {
    "board": ([], [*BASE_FE, "agency_ori"]),
    "no_month": ([], ["time_bin", "weekday", "agency_ori"]),
    "drivers": ([DRIVERS], [*BASE_FE, "agency_ori"]),
    "no_lighting": ([NO_LIGHTING], [*BASE_FE, "agency_ori"]),
    "place_only": ([PLACE_ONLY], [*BASE_FE, "agency_ori"]),
    "evening": ([EVENING], [*BASE_FE, "agency_ori"]),
    "ours_sample": ([DRIVERS, NO_LIGHTING, PLACE_ONLY, EVENING], [*BASE_FE, "agency_ori"]),
    "place_fe": ([], [*BASE_FE, "sun_geoid"]),
}


def codes(s):
    return s.cast(pl.String).rank("dense").to_numpy().astype(int) - 1


def dummies(s):
    """Sparse indicators, first level dropped."""
    c = codes(s)
    m = sparse.csr_matrix((np.ones(len(c)), (np.arange(len(c)), c)))
    return m[:, 1:]


def lpm(df, fes):
    """OLS of minority on dark + fixed effects, SEs clustered by stop."""
    n = len(df)
    y = df["minority"].to_numpy().astype(float)
    X = sparse.hstack([
        sparse.csr_matrix(df["dark"].to_numpy().astype(float)[:, None]),
        sparse.csr_matrix(np.ones((n, 1))),
        *[dummies(df[f]) for f in fes if df[f].n_unique() > 1],
    ]).tocsr()
    bread = np.linalg.pinv((X.T @ X).toarray(), hermitian=True)
    beta = bread @ (X.T @ y)
    resid = y - X @ beta
    g = codes(df["doj_record_id"])
    n_g = g.max() + 1
    # influence of each row on the dark coefficient, summed within stop
    score = np.bincount(g, weights=(X @ bread[0]) * resid)
    se = np.sqrt((score ** 2).sum() * n_g / (n_g - 1) * (n - 1) / (n - X.shape[1]))
    return beta[0], se


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--published", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    with open(args.published) as f:
        published = yaml.safe_load(f)

    persons = pl.read_parquet(args.input).filter(
        pl.col("data_year").is_in(list(published)),
        pl.col("reason_for_stop") == 1,
        pl.col("call_for_service").fill_null(0) == 0,
    ).with_columns(
        pl.format("{}_{}", "period", (pl.col("stop_minute") - pl.col("window_start")) // BIN_MINUTES)
        .alias("time_bin"),
        pl.col("date").dt.weekday().alias("weekday"),
        pl.col("date").dt.month().alias("month"),
    )

    rows = []
    for year, agencies in published.items():
        for agency, groups in agencies.items():
            d = persons.filter(pl.col("data_year") == year)
            if agency == "MUNI":
                d = d.filter(pl.col("agency_ori") != CHP)
            elif agency != "ALL":
                d = d.filter(pl.col("agency_ori") == agency)
            for group, (pub_coef, pub_se, pub_n) in groups.items():
                g = d.filter(pl.col("rae_full").is_in([GROUPS[group], WHITE])).with_columns(
                    (pl.col("rae_full") == GROUPS[group]).alias("minority"))
                for variant, (filters, fes) in VARIANTS.items():
                    v = g.filter(*filters) if filters else g
                    coef, se = lpm(v, fes)
                    rows.append({
                        "data_year": year, "agency_ori": agency, "group": group, "variant": variant,
                        "n": len(v), "coef": coef, "se": se,
                        "published_n": pub_n, "published_coef": pub_coef, "published_se": pub_se,
                    })

    names = persons.group_by("agency_ori").agg(pl.col("agency_name").mode().first())
    out = pl.DataFrame(rows).join(names, on="agency_ori", how="left", maintain_order="left")
    out.write_csv(args.output)

    with pl.Config(tbl_rows=200, tbl_cols=20, float_precision=4, tbl_width_chars=200):
        print(out.filter(pl.col("agency_ori").is_in(["ALL", "MUNI", CHP])).drop("agency_name"))


if __name__ == "__main__":
    main()
