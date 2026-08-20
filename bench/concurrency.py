"""
Mixed read/write concurrent throughput workload. Spins up N worker
threads (each with its own adapter connection — connections are not
thread-safe to share), runs a stated read/write mix for a fixed
duration, and reports sustained queries/second.

Usage:
    python bench/concurrency.py --platform cognodb --clients 10 20 40 \
        --duration 20 --write-ratio 0.2
"""

import argparse
import csv
import json
import random
import sys
import threading
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from adapters import build_adapter


def load_ids(nodes_path):
    with open(nodes_path, encoding="utf-8") as f:
        return [r["id"] for r in csv.DictReader(f)]


def worker(platform_cfg, ids, duration_s, write_ratio, counters, idx):
    adapter = None
    ops = errors = 0
    try:
        adapter = build_adapter(platform_cfg)
        adapter.connect()
        rng = random.Random(idx)
        end = time.monotonic() + duration_s
        while time.monotonic() < end:
            try:
                if rng.random() < write_ratio:
                    a, b = rng.choice(ids), rng.choice(ids)
                    adapter.write_one(a, b)
                else:
                    adapter.one_hop(rng.choice(ids))
                ops += 1
            except Exception:
                errors += 1
    except Exception:
        errors += 1
    finally:
        if adapter is not None:
            try:
                adapter.close()
            except Exception:
                errors += 1
        counters[idx] = {"ops": ops, "errors": errors}


def run_for_concurrency(platform_cfg, ids, n_clients, duration_s, write_ratio):
    counters = [None] * n_clients
    threads = [
        threading.Thread(target=worker, args=(platform_cfg, ids, duration_s, write_ratio, counters, i))
        for i in range(n_clients)
    ]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall_s = time.perf_counter() - t0

    total_ops = sum(c["ops"] for c in counters)
    total_errors = sum(c["errors"] for c in counters)
    return {
        "clients": n_clients,
        "write_ratio": write_ratio,
        "duration_s": duration_s,
        "wall_s": round(wall_s, 2),
        "total_ops": total_ops,
        "total_errors": total_errors,
        "queries_per_second": round(total_ops / wall_s, 1) if wall_s > 0 else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True)
    ap.add_argument("--config", default="config/databases.yaml")
    ap.add_argument("--nodes", default="dataset/nodes.csv")
    ap.add_argument("--clients", type=int, nargs="+", default=[10, 20, 40])
    ap.add_argument("--duration", type=int, default=20, help="seconds per concurrency level")
    ap.add_argument("--write-ratio", type=float, default=0.2)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.duration <= 0:
        ap.error("--duration must be greater than zero")
    if not 0 <= args.write_ratio <= 1:
        ap.error("--write-ratio must be between 0 and 1")
    if any(n <= 0 for n in args.clients):
        ap.error("all --clients values must be greater than zero")
    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    try:
        platform_cfg = next(p for p in cfg["platforms"] if p["name"] == args.platform)
    except StopIteration:
        ap.error(f"unknown platform {args.platform!r}; choose one from config/databases.yaml")
    ids = load_ids(args.nodes)
    if not ids:
        ap.error(f"{args.nodes} contains no nodes; run dataset/prepare_dataset.py first")

    sweep_results = []
    for n in args.clients:
        print(f"[{args.platform}] running {n} concurrent clients for {args.duration}s "
              f"(write ratio={args.write_ratio}) ...")
        r = run_for_concurrency(platform_cfg, ids, n, args.duration, args.write_ratio)
        print(json.dumps(r, indent=2))
        sweep_results.append(r)

    out_path = Path(args.out or f"results/{args.platform}_concurrency.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"platform": args.platform, "sweep": sweep_results}, indent=2))
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
