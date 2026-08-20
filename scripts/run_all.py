"""
Cross-platform pipeline runner:
dataset -> load -> workloads -> concurrency sweep -> report

Usage:
    python scripts/run_all.py                          # runs all configured platforms
    python scripts/run_all.py --platform cognodb       # runs single platform
    python scripts/run_all.py --synthetic --target-edges 1000  # fast test run
    python scripts/run_all.py --skip-dataset           # uses existing dataset
    python scripts/run_all.py --skip-concurrency       # skips concurrency sweep
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")


def run_cmd(cmd, cwd=PROJECT_ROOT):
    cmd_str = " ".join(cmd) if isinstance(cmd, list) else cmd
    print(f"\n>> Running: {cmd_str}")
    res = subprocess.run(cmd, cwd=cwd, env=os.environ.copy())
    if res.returncode != 0:
        print(f"ERROR: Command failed with exit code {res.returncode}: {cmd_str}")
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description="Run benchmark pipeline across platforms")
    ap.add_argument("--platform", default=None, help="Run only this platform (e.g. cognodb)")
    ap.add_argument("--config", default="config/databases.yaml")
    ap.add_argument("--target-edges", type=int, default=150000)
    ap.add_argument("--synthetic", action="store_true", help="Generate synthetic graph instead of SNAP download")
    ap.add_argument("--skip-dataset", action="store_true", help="Skip dataset generation if files already exist")
    ap.add_argument("--skip-load", action="store_true", help="Skip data loading step")
    ap.add_argument("--skip-bench", action="store_true", help="Skip read workloads benchmark")
    ap.add_argument("--skip-concurrency", action="store_true", help="Skip concurrency sweep")
    ap.add_argument("--iterations", type=int, default=150)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--concurrency-clients", type=int, nargs="+", default=[1, 10, 40])
    ap.add_argument("--concurrency-duration", type=int, default=20)
    args = ap.parse_args()

    py = sys.executable

    # 1. Dataset preparation
    nodes_file = PROJECT_ROOT / "dataset" / "nodes.csv"
    edges_file = PROJECT_ROOT / "dataset" / "edges.csv"
    
    if not args.skip_dataset and (not nodes_file.exists() or not edges_file.exists() or args.synthetic):
        print("=" * 60)
        print("Step 1: Preparing Dataset")
        print("=" * 60)
        dl_cmd = [py, "dataset/download_dataset.py", "--target-edges", str(args.target_edges)]
        if args.synthetic:
            dl_cmd.append("--synthetic")
        if not run_cmd(dl_cmd):
            sys.exit(1)

        if not run_cmd([py, "dataset/prepare_dataset.py"]):
            sys.exit(1)

    # 2. Identify platforms
    with open(PROJECT_ROOT / args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    if args.platform:
        platforms = [p["name"] for p in cfg["platforms"] if p["name"] == args.platform]
        if not platforms:
            print(f"Error: Platform '{args.platform}' not found in {args.config}")
            sys.exit(1)
    else:
        platforms = [p["name"] for p in cfg["platforms"]]

    print(f"\nPlatforms to benchmark: {', '.join(platforms)}")

    # 3. Execute per-platform steps
    for p in platforms:
        print("\n" + "=" * 60)
        print(f"Benchmarking Platform: {p}")
        print("=" * 60)

        # A. Load data
        if not args.skip_load:
            print(f"\n--- [{p}] Loading Data ---")
            if not run_cmd([py, "loaders/load_data.py", "--platform", p]):
                print(f"Warning: Loading failed for {p}; continuing with next steps...")

        # B. Read workloads
        if not args.skip_bench:
            print(f"\n--- [{p}] Running Read Workloads ---")
            if not run_cmd([py, "bench/run_benchmark.py", "--platform", p, 
                            "--iterations", str(args.iterations), "--warmup", str(args.warmup)]):
                print(f"Warning: Workloads failed for {p}; continuing...")

        # C. Concurrency sweep
        if not args.skip_concurrency:
            print(f"\n--- [{p}] Running Concurrency Sweep ---")
            clients_args = [str(c) for c in args.concurrency_clients]
            if not run_cmd([py, "bench/concurrency.py", "--platform", p,
                            "--clients"] + clients_args + 
                           ["--duration", str(args.concurrency_duration), "--write-ratio", "0.2"]):
                print(f"Warning: Concurrency sweep failed for {p}; continuing...")

    # 4. Generate report
    print("\n" + "=" * 60)
    print("Step 4: Generating Benchmark Report")
    print("=" * 60)
    results_md = PROJECT_ROOT / "results" / "RESULTS.md"
    results_md.parent.mkdir(parents=True, exist_ok=True)
    with open(results_md, "w", encoding="utf-8") as out_f:
        res = subprocess.run([py, "bench/report.py"], cwd=PROJECT_ROOT, stdout=out_f, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            print(f"Wrote report to {results_md}")
        else:
            print(f"Report generation error: {res.stderr}")


if __name__ == "__main__":
    main()
