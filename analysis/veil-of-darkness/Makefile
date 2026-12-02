# Veil-of-darkness test (Grogger & Ridgeway 2006) per agency: within the
# inter-twilight window, does the minority share of stopped drivers drop
# after dark, when officers can less easily see race?
#
# prep.py builds the sample (everyone in traffic-violation stops, place-level
# locations, inter-twilight window, twilight dropped, lighting violations
# flagged via the CJIS offense code table); fit.py drops those and runs
# per-agency logistic regressions of minority vs White on dark + time-of-day
# spline + year + place, plus a random-effects statewide summary.
#
# Driver-definition sensitivity (research-note.md): fit.py --definition picks
# whose race stands for the stop; compare.py lines the results up. The
# primary result, vod_by_agency.csv, is the "current" definition.

CLEAN := ../../individual/RIPA-statewide/clean/output
SUN := ../../match/stop-sun-times/output
CODES := ../../individual/cjis-offense-codes/fetch/output/offense_codes.parquet
YEARS := 2018 2019 2020 2021 2022 2023 2024
# many small logits: multithreaded BLAS only adds contention
export OMP_NUM_THREADS := 1
export OPENBLAS_NUM_THREADS := 1

DEFS := current a b1 b2 d  # c is 2024-only: see DEFS_2024
DEFS_2024 := current a b1 c
FITS := $(patsubst %,output/vod_by_agency_%.csv,$(DEFS)) \
	$(patsubst %,output/vod_by_agency_%_2024.csv,$(DEFS_2024))

.PHONY: all clean

all: output/vod_by_agency.csv output/compare_statewide.csv

output/vod_persons.parquet: src/prep.py hand/night_visible_violations.yaml $(CODES) \
		$(patsubst %,$(CLEAN)/%.parquet,$(YEARS)) $(patsubst %,$(SUN)/%.parquet,$(YEARS))
	mkdir -p output
	uv run src/prep.py --stops $(patsubst %,$(CLEAN)/%.parquet,$(YEARS)) \
		--sun $(patsubst %,$(SUN)/%.parquet,$(YEARS)) \
		--offense-codes $(CODES) --night-visible hand/night_visible_violations.yaml --output $@

output/vod_by_agency.csv: output/vod_by_agency_current.csv
	cp $< $@

output/vod_by_agency_%_2024.csv: src/fit.py output/vod_persons.parquet
	uv run src/fit.py --input output/vod_persons.parquet --definition $* --years 2024 --output $@

output/vod_by_agency_%.csv: src/fit.py output/vod_persons.parquet
	uv run src/fit.py --input output/vod_persons.parquet --definition $* --output $@

output/compare_statewide.csv: src/compare.py $(FITS)
	uv run src/compare.py --fits $(FITS) --persons output/vod_persons.parquet \
		--statewide $@ --by-intensity output/compare_by_intensity.csv \
		--agency output/compare_agency.csv

clean:
	rm -rf output/*
