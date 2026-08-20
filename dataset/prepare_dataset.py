"""
Reads dataset/sample.csv (src,dst edge list) and emits:
  - dataset/nodes.csv   (id, group)   group is a synthetic 20-bucket
                                       label so the indexed-lookup and
                                       aggregation workloads have
                                       something meaningful to filter/
                                       group on (soc-Pokec ships this
                                       kind of categorical attribute in
                                       its full profile file too, but we
                                       synthesize it here to keep the
                                       loader platform-agnostic and not
                                       dependent on downloading the much
                                       larger profile dump).
  - dataset/edges.csv   (src, dst)
  - dataset/manifest.json  (node_count, edge_count, source, sampled_at)

Usage: python dataset/prepare_dataset.py
"""

import csv
import hashlib
import json
import time
from pathlib import Path

IN_PATH = Path("dataset/sample.csv")
NODES_OUT = Path("dataset/nodes.csv")
EDGES_OUT = Path("dataset/edges.csv")
MANIFEST_OUT = Path("dataset/manifest.json")
N_GROUPS = 20


def group_for(node_id: str) -> int:
    # Deterministic pseudo-random bucket so re-runs are reproducible
    # without storing an extra random-seed file.
    h = hashlib.md5(node_id.encode()).hexdigest()
    return int(h, 16) % N_GROUPS


def main():
    nodes = set()
    edges = []
    if not IN_PATH.exists():
        raise FileNotFoundError(f"Missing {IN_PATH}; run dataset/download_dataset.py first")
    with open(IN_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            nodes.add(row["src"])
            nodes.add(row["dst"])
            edges.append((row["src"], row["dst"]))

    with open(NODES_OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "group"])
        for n in sorted(nodes):
            w.writerow([n, group_for(n)])

    with open(EDGES_OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst"])
        for s, d in edges:
            w.writerow([s, d])

    manifest = {
        "source": "SNAP soc-Pokec-relationships (https://snap.stanford.edu/data/soc-Pokec.html)",
        "sampling_method": "BFS sample from a random seed node (see download_dataset.py)",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "n_groups": N_GROUPS,
        "prepared_at_unix": int(time.time()),
    }
    with open(MANIFEST_OUT, "w") as f:
        json.dump(manifest, f, indent=2)

    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
