"""Build the veil-of-darkness analysis sample: everyone stopped in
traffic-violation stops in the inter-twilight window, with race, stop
role fields, and whether it was dark.

One row per person stopped. fit.py chooses which persons (or a stop-level
aggregate) stand in for "the driver" via --definition; see
research-note.md for why that choice matters.

The output is the broad sample needed to replicate the RIPA Board's
analysis (board.py), with flags that narrow it to the primary universe
(`primary_universe` in fit.py, following Grogger & Ridgeway 2006; Pierson et
al. 2020):
  - Any person has REASON_FOR_STOP = 1 (traffic violation). All persons in
    those stops are kept, whatever their own reason. `person1_traffic`:
    person #1 does (primary; the rest are <0.2% of stops).
  - Every resolved location. `place_level`: match_method place/alias
    (primary); county-centroid sun times are coarse for twilight
    comparisons.
  - Inter-twilight windows: stop clock time between the earliest and latest
    civil dusk (`period` evening; primary) or dawn (`period` morning) of the
    year at that location, so every clock time in the window is light on
    some dates and dark on others. `window_start` is the window's first
    minute.
  - Twilight (sunset <= t < dusk, dawn <= t < sunrise) dropped as ambiguous.

Each person also gets their CJIS offense code's statute section and a
`night_visible` flag (hand/night_visible_violations.yaml: lighting
violations); `stop_night_visible` is true if any person in the stop has
one, and fit.py excludes those stops under every definition. Codes
missing from the current DOJ table (retired, e.g. 54099) get null statute
fields and night_visible = false.
"""

import argparse

import polars as pl
import yaml

PLACE_METHODS = ["place", "alias"]


def night_visible(cfg):
    vc = cfg["vehicle_code"]
    secnum = pl.col("statute_section").str.extract(r"^(\d+)").cast(pl.Int32, strict=False)
    in_range = pl.lit(False)
    for lo, hi in vc["section_ranges"]:
        in_range = in_range | secnum.is_between(lo, hi)
    flag = (pl.col("statute_code") == "VC") & (in_range | pl.col("statute_section").is_in(vc["sections"]))
    return flag.fill_null(False)


def read_stops(path):
    # filter after collect: predicate pushdown on all-null parquet
    # columns (TOS_*/PASSENGER_* before 2024) raises a ShapeError in polars
    df = pl.read_parquet(path, columns=[
        "DOJ_RECORD_ID", "PERSON_NUMBER", "AGENCY_NAME", "RAE_FULL", "REASON_FOR_STOP",
        "RFS_TRAFFIC_VIOLATION_TYPE", "RFS_TRAFFIC_VIOLATION_CODE",
        "TOS_VEHICULAR", "PASSENGER_IN_VEHICLE", "CALL_FOR_SERVICE",
    ]).select(
        pl.col("DOJ_RECORD_ID").alias("doj_record_id"),
        pl.col("PERSON_NUMBER").cast(pl.Int16).alias("person_number"),
        pl.col("AGENCY_NAME").alias("agency_name"),
        pl.col("RAE_FULL").cast(pl.Int8).alias("rae_full"),
        pl.col("REASON_FOR_STOP").cast(pl.Int8).alias("reason_for_stop"),
        pl.col("RFS_TRAFFIC_VIOLATION_TYPE").cast(pl.Int8).alias("violation_type"),
        pl.col("RFS_TRAFFIC_VIOLATION_CODE").str.strip_chars_start("0").alias("offense_code"),
        pl.col("TOS_VEHICULAR").cast(pl.Int8).alias("tos_vehicular"),
        pl.col("PASSENGER_IN_VEHICLE").cast(pl.Int8).alias("passenger"),
        pl.col("CALL_FOR_SERVICE").cast(pl.Int8).alias("call_for_service"),
    )
    traffic = df.filter(pl.col("reason_for_stop") == 1).group_by("doj_record_id").agg(
        (pl.col("person_number") == 1).any().alias("person1_traffic"))
    return df.join(traffic, on="doj_record_id", how="inner")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stops", nargs="+", required=True)
    parser.add_argument("--sun", nargs="+", required=True)
    parser.add_argument("--offense-codes", required=True)
    parser.add_argument("--night-visible", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    with open(args.night_visible) as f:
        cfg = yaml.safe_load(f)
    codes = pl.read_parquet(
        args.offense_codes, columns=["offense_code", "statute_code", "statute_section", "description"]
    )
    persons = (
        pl.concat([read_stops(p) for p in args.stops])
        .join(codes, on="offense_code", how="left")
        .with_columns(night_visible(cfg).alias("night_visible"))
        .with_columns(pl.col("night_visible").any().over("doj_record_id").alias("stop_night_visible"))
    )

    sun = (
        pl.scan_parquet(args.sun)
        .filter(pl.col("sun_geoid").is_not_null())
        .select(
            "doj_record_id", "data_year", "agency_ori", "sun_geoid", "date",
            "stop_minute", "dawn_minute", "sunset_minute", "dusk_minute", "light",
            pl.col("match_method").is_in(PLACE_METHODS).alias("place_level"),
        )
        .collect()
    )
    window = sun.group_by("sun_geoid").agg(
        pl.col("dusk_minute").min().alias("evening_start"),
        pl.col("dusk_minute").max().alias("evening_end"),
        pl.col("dawn_minute").min().alias("morning_start"),
        pl.col("dawn_minute").max().alias("morning_end"),
    )
    minute = pl.col("stop_minute")
    evening = minute.is_between("evening_start", "evening_end")
    morning = minute.is_between("morning_start", "morning_end")

    df = (
        persons.join(sun, on="doj_record_id", how="inner")
        .join(window, on="sun_geoid")
        .filter(evening | morning, pl.col("light") != "twilight")
        .with_columns(
            (pl.col("light") == "dark").alias("dark"),
            pl.when(evening).then(pl.lit("evening")).otherwise(pl.lit("morning")).alias("period"),
            pl.when(evening).then("evening_start").otherwise("morning_start").alias("window_start"),
        )
        .drop("light", "evening_start", "evening_end", "morning_start", "morning_end")
        .sort("doj_record_id", "person_number")
    )
    df.write_parquet(args.output)

    n_stops = df["doj_record_id"].n_unique()
    print(f"{persons['doj_record_id'].n_unique():,} traffic stops; {n_stops:,} in inter-twilight windows "
          f"(non-twilight), {len(df):,} persons")
    print(f"offense code unmatched: {df['statute_code'].is_null().mean():.1%} of persons")
    print(df.group_by("period", "place_level", "person1_traffic").agg(
        pl.col("doj_record_id").n_unique().alias("stops")).sort("stops", descending=True))
    print(df.group_by("data_year").agg(
        pl.col("doj_record_id").n_unique().alias("stops"), pl.len().alias("persons"),
        (pl.col("person_number") > 1).mean().alias("share_person_gt1"),
        pl.col("dark").mean().alias("share_dark"),
    ).sort("data_year"))
    p1 = df.filter(pl.col("person_number") == 1)
    print(p1.group_by("violation_type", "stop_night_visible").agg(
        pl.len(), pl.col("dark").mean().alias("share_dark")
    ).sort("violation_type", "stop_night_visible"))


if __name__ == "__main__":
    main()
