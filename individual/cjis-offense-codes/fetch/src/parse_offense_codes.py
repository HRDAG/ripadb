"""Parse the CA DOJ CJIS offense code table (chsoff.csv: quoted, no header).

DOJ publishes no record layout; fields kept here are the ones whose
meaning is evident from the contents. offense_code drops leading zeros to
match RIPA (per the RIPA README, "00003" appears as "3").
"""

import argparse

import polars as pl

FIELDS = {
    "column_2": "offense_code",
    "column_4": "statute_section",   # e.g. "24250", "24252(A)(1)"
    "column_5": "statute_code",      # VC, PC, HS, ...
    "column_6": "description",
    "column_8": "offense_level",     # F / M / I (infraction) / X
    "column_13": "effective_date",
    "column_14": "expiry_date",      # 99999999 = active
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    df = (
        pl.read_csv(args.input, has_header=False, infer_schema=False)
        .select([pl.col(k).alias(v) for k, v in FIELDS.items()])
        .with_columns(
            pl.col("offense_code").str.strip_chars_start("0"),
            pl.col("effective_date").str.to_date("%Y%m%d"),
            pl.when(pl.col("expiry_date") == "99999999").then(None)
            .otherwise(pl.col("expiry_date")).str.to_date("%Y%m%d").alias("expiry_date"),
        )
        .sort("offense_code")
    )
    assert df["offense_code"].is_unique().all(), "offense_code not unique"
    df.write_parquet(args.output)
    print(f"{args.output}: {len(df):,} codes")
    print(df.group_by("statute_code").len().sort("len", descending=True).head(8))


if __name__ == "__main__":
    main()
