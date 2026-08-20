"""
Loads dataset/nodes.csv and dataset/edges.csv into one platform via its
adapter, in fixed-size batches, and records ingest throughput.

Usage:
    python loaders/load_data.py --platform cognodb
    python loaders/load_data.py --platform cognodb --batch-size 25   # override if it still times out
"""

import argparse
import csv
import json
import time
from pathlib import Path

import yaml

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from adapters import build_adapter
from adapters.base import NodeBatch, EdgeBatch


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def chunks(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True, help="name field from config/databases.yaml")
    ap.add_argument("--config", default="config/databases.yaml")
    ap.add_argument("--batch-size", type=int, default=None,
                     help="overrides config's load_batch_size for this platform if set")
    ap.add_argument("--nodes", default="dataset/nodes.csv")
    ap.add_argument("--edges", default="dataset/edges.csv")
    wipe_group = ap.add_mutually_exclusive_group()
    wipe_group.add_argument("--wipe-first", dest="wipe_first", action="store_true",
                            help="delete existing benchmark data before loading (default)")
    wipe_group.add_argument("--no-wipe-first", dest="wipe_first", action="store_false",
                            help="keep existing data; useful only for incremental loads")
    ap.set_defaults(wipe_first=True)
    ap.add_argument("--out", default=None, help="where to write the load-timing JSON")
    ap.add_argument("--progress-every", type=int, default=10,
                     help="print a progress line every N batches")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    try:
        platform_cfg = next(p for p in cfg["platforms"] if p["name"] == args.platform)
    except StopIteration:
        ap.error(f"unknown platform {args.platform!r}; choose one from config/databases.yaml")
    adapter = build_adapter(platform_cfg)
    if args.batch_size is not None and args.batch_size <= 0:
        ap.error("--batch-size must be greater than zero")

    nodes = read_csv(args.nodes)
    edges = read_csv(args.edges)
    if not nodes:
        ap.error(f"{args.nodes} contains no nodes; run dataset/prepare_dataset.py first")

    adapter.connect()
    batch_size = args.batch_size or platform_cfg.get("load_batch_size", 500)

    print(f"[{args.platform}] loading {len(nodes)} nodes, {len(edges)} edges "
          f"in batches of {batch_size} ...")

    try:
        if args.wipe_first:
            print(f"[{args.platform}] wiping existing data ...")
            adapter.wipe()

        t0 = time.perf_counter()
        for batch in chunks(nodes, batch_size):
            ids = [r["id"] for r in batch]
            props = [{"group": int(r["group"])} for r in batch]
            adapter.load_nodes(NodeBatch(label="Node", ids=ids, properties=props))
        node_load_s = time.perf_counter() - t0

        t1 = time.perf_counter()
        for batch in chunks(edges, batch_size):
            src = [r["src"] for r in batch]
            dst = [r["dst"] for r in batch]
            adapter.load_edges(EdgeBatch(rel_type="FOLLOWS", src_ids=src, dst_ids=dst))
        edge_load_s = time.perf_counter() - t1

        print(f"[{args.platform}] creating indexes ...")
        adapter.create_indexes()

        total_s = node_load_s + edge_load_s
        result = {
            "platform": args.platform,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "node_load_seconds": round(node_load_s, 3),
            "edge_load_seconds": round(edge_load_s, 3),
            "total_load_seconds": round(total_s, 3),
            "nodes_per_second": round(len(nodes) / node_load_s, 1) if node_load_s > 0 else None,
            "relationships_per_second": round(len(edges) / edge_load_s, 1) if edge_load_s > 0 else None,
            "indexed_properties": adapter.indexed_properties,
        }
        print(json.dumps(result, indent=2))

        out_path = Path(args.out or f"results/{args.platform}_load.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2))
        print(f"Wrote {out_path}")

    finally:
        adapter.close()


if __name__ == "__main__":
    main()
