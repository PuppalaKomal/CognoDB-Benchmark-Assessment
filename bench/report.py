"""
Reads every results/<platform>_load.json, results/<platform>_workloads.json,
and results/<platform>_concurrency.json and renders the markdown tables
that go into README.md's Results section.

Usage:
    python bench/report.py > results/RESULTS.md
"""

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import yaml

RESULTS_DIR = Path("results")
CONFIG = Path("config/databases.yaml")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def main():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    platforms = [p["name"] for p in cfg["platforms"]]

    load_rows, hop_rows, lookup_rows, agg_rows, foot_rows = [], [], [], [], []
    concurrency_sections = []

    for name in platforms:
        load = load_json(RESULTS_DIR / f"{name}_load.json")
        wl = load_json(RESULTS_DIR / f"{name}_workloads.json")
        conc = load_json(RESULTS_DIR / f"{name}_concurrency.json")

        if load:
            load_rows.append(
                f"| {name} | {load['node_count']} | {load['edge_count']} | "
                f"{load['nodes_per_second']} | {load['relationships_per_second']} | "
                f"{load['total_load_seconds']}s |"
            )
        else:
            load_rows.append(f"| {name} | _no data — run loaders/load_data.py_ | | | | |")

        if wl:
            for hop, key in [("1-hop", "one_hop"), ("2-hop", "two_hop"), ("3-hop", "three_hop")]:
                d = wl.get(key, {})
                hop_rows.append(f"| {name} | {hop} | {d.get('p50_ms')} | {d.get('p95_ms')} | {d.get('errors')} |")
            pl, il = wl.get("point_lookup", {}), wl.get("indexed_lookup", {})
            lookup_rows.append(
                f"| {name} | {pl.get('p50_ms')} | {pl.get('p95_ms')} | "
                f"{il.get('p50_ms')} | {il.get('p95_ms')} | {wl.get('indexed_properties')} |"
            )
            agg = wl.get("aggregation", {})
            agg_rows.append(f"| {name} | {agg.get('p50_ms')} | {agg.get('p95_ms')} |")
            fp = wl.get("footprint", {})
            foot_rows.append(f"| {name} | {json.dumps(fp)} |")
        else:
            hop_rows.append(f"| {name} | _no data — run bench/run_benchmark.py_ | | | |")
            lookup_rows.append(f"| {name} | | | | | |")
            agg_rows.append(f"| {name} | | |")
            foot_rows.append(f"| {name} | not observable / not yet run |")

        if conc:
            lines = [f"### {name}", "", "| Clients | Write ratio | QPS | Total ops | Errors |", "|---|---|---|---|---|"]
            for s in conc["sweep"]:
                lines.append(
                    f"| {s['clients']} | {s['write_ratio']} | {s['queries_per_second']} | "
                    f"{s['total_ops']} | {s['total_errors']} |"
                )
            concurrency_sections.append("\n".join(lines))

    out = []
    out.append("## Data Loading\n")
    out.append("| Platform | Nodes | Relationships | Nodes/s | Rels/s | Total load time |")
    out.append("|---|---|---|---|---|---|")
    out += load_rows

    out.append("\n## Traversal Latency (p50 / p95, ms)\n")
    out.append("| Platform | Hop depth | p50 (ms) | p95 (ms) | Errors |")
    out.append("|---|---|---|---|---|")
    out += hop_rows

    out.append("\n## Lookups (p50 / p95, ms)\n")
    out.append("| Platform | Point p50 | Point p95 | Indexed p50 | Indexed p95 | Indexed properties |")
    out.append("|---|---|---|---|---|---|")
    out += lookup_rows

    out.append("\n## Aggregation (p50 / p95, ms)\n")
    out.append("| Platform | p50 (ms) | p95 (ms) |")
    out.append("|---|---|---|")
    out += agg_rows

    out.append("\n## Footprint\n")
    out.append("| Platform | Observed |")
    out.append("|---|---|")
    out += foot_rows

    out.append("\n## Mixed Read/Write Concurrency Sweep\n")
    if concurrency_sections:
        out.append("\n\n".join(concurrency_sections))
    else:
        out.append("_No data yet — run bench/concurrency.py for each platform._")

    print("\n".join(out))


if __name__ == "__main__":
    main()
