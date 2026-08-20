"""
Runs the required read workloads (1/2/3-hop traversal, point lookup,
indexed lookup, aggregation) against one platform, >=100 iterations
each after warm-up, and writes p50/p95 results to results/<platform>.json.

Usage:
    python bench/run_benchmark.py --platform cognodb --iterations 150
"""

import argparse
import csv
import json
import random
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from adapters import build_adapter
from bench.timing import time_calls


def load_sample_ids(nodes_path, n):
    with open(nodes_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    rng = random.Random(7)
    sample = rng.sample(rows, min(n, len(rows)))
    return [r["id"] for r in sample], [int(r["group"]) for r in sample]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True)
    ap.add_argument("--config", default="config/databases.yaml")
    ap.add_argument("--nodes", default="dataset/nodes.csv")
    ap.add_argument("--iterations", type=int, default=150,
                     help="total calls per workload; must be >=100 after warm-up per assignment spec")
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.iterations < 100:
        ap.error("--iterations must be at least 100")
    if args.warmup < 0:
        ap.error("--warmup cannot be negative")
    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    try:
        platform_cfg = next(p for p in cfg["platforms"] if p["name"] == args.platform)
    except StopIteration:
        ap.error(f"unknown platform {args.platform!r}; choose one from config/databases.yaml")
    adapter = build_adapter(platform_cfg)
    ids, groups = load_sample_ids(args.nodes, args.iterations + args.warmup)
    if not ids:
        ap.error(f"{args.nodes} contains no nodes; run dataset/prepare_dataset.py first")

    adapter.connect()

    results = {"platform": args.platform, "iterations": args.iterations, "warmup": args.warmup}

    try:
        print(f"[{args.platform}] 1-hop ...")
        results["one_hop"] = time_calls(adapter.one_hop, ids, warmup=args.warmup)

        print(f"[{args.platform}] 2-hop ...")
        results["two_hop"] = time_calls(adapter.two_hop, ids, warmup=args.warmup)

        print(f"[{args.platform}] 3-hop ...")
        results["three_hop"] = time_calls(adapter.three_hop, ids, warmup=args.warmup)

        print(f"[{args.platform}] point lookup ...")
        results["point_lookup"] = time_calls(adapter.point_lookup, ids, warmup=args.warmup)

        print(f"[{args.platform}] indexed lookup ...")
        results["indexed_lookup"] = time_calls(adapter.indexed_lookup, groups, warmup=args.warmup)

        print(f"[{args.platform}] aggregation ...")
        agg_calls = [None] * (args.iterations + args.warmup)
        results["aggregation"] = time_calls(lambda _: adapter.aggregation(), agg_calls, warmup=args.warmup)

        print(f"[{args.platform}] footprint ...")
        results["footprint"] = adapter.footprint()
        results["indexed_properties"] = getattr(adapter, "indexed_properties", [])

        print(json.dumps(results, indent=2))

        out_path = Path(args.out or f"results/{args.platform}_workloads.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2))
        print(f"Wrote {out_path}")
    finally:
        adapter.close()


if __name__ == "__main__":
    main()
