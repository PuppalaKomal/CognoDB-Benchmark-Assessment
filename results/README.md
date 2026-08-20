# results/

Raw JSON output lands here, one file per platform per stage:

- `<platform>_load.json` — from `loaders/load_data.py`
- `<platform>_workloads.json` — from `bench/run_benchmark.py`
- `<platform>_concurrency.json` — from `bench/concurrency.py`

`bench/report.py` reads all of these and renders `results/RESULTS.md`,
whose content should be pasted into the main `README.md`'s Results
section (section 6).

This directory is intentionally checked into git (unlike `dataset/*.csv`)
so the raw numbers behind the README tables are auditable — the README
should never contain a number that isn't traceable back to a JSON file
here.
