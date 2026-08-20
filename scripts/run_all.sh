#!/usr/bin/env bash
# End-to-end run across every platform in config/databases.yaml:
# prepare dataset -> load -> workloads -> concurrency sweep -> report.
#
# Requires: .env filled in (see .env.example) with credentials for all
# five platforms, and Python deps installed (pip install -r requirements.txt).
# All five platforms are managed cloud free tiers — no Docker required.
set -euo pipefail

source .env 2>/dev/null || true
export $(grep -v '^#' .env 2>/dev/null | xargs) 2>/dev/null || true

PLATFORMS=(cognodb neo4j_aura_free memgraph_cloud arangodb_oasis falkordb_cloud)

if [ ! -f dataset/nodes.csv ]; then
  echo "== Preparing dataset =="
  python dataset/download_dataset.py --target-edges 150000
  python dataset/prepare_dataset.py
fi

for p in "${PLATFORMS[@]}"; do
  echo "== [$p] Loading =="
  python loaders/load_data.py --platform "$p"

  echo "== [$p] Workloads =="
  python bench/run_benchmark.py --platform "$p" --iterations 150 --warmup 20

  echo "== [$p] Concurrency sweep =="
  python bench/concurrency.py --platform "$p" --clients 1 10 40 --duration 20 --write-ratio 0.2
done

echo "== Generating report =="
python bench/report.py > results/RESULTS.md
echo "Wrote results/RESULTS.md — paste its contents into README.md's Results section."
