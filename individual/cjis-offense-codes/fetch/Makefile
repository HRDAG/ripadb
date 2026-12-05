# CA DOJ CJIS offense code table ("With LEI codes"), mapping the offense
# codes used in RIPA RFS_*_CODE / ROS_*_CDS fields to statute sections.
# https://oag.ca.gov/law/code-tables
#
# The URL serves the current table (no versioned archive); retired codes
# drop out of it, so a few RIPA codes don't match (notably 54099).

URL := https://oag.ca.gov/sites/all/files/agweb/law-enforcement/code-tables/chsoff.csv

.PHONY: all clean

all: output/offense_codes.parquet

output/raw/chsoff.csv:
	mkdir -p output/raw
	curl -sSfL -o $@ $(URL)

output/offense_codes.parquet: src/parse_offense_codes.py output/raw/chsoff.csv
	uv run src/parse_offense_codes.py --input output/raw/chsoff.csv --output $@

clean:
	rm -rf output/*
