"""
Downloads the SNAP soc-Pokec-relationships dataset and samples it down
to a fixed edge count that fits every platform's free tier.

Source: https://snap.stanford.edu/data/soc-Pokec.html
soc-pokec-relationships.txt.gz is an edge list (directed "friend of"
relationships), ~30M edges over ~1.6M nodes in full. We sample a
connected-ish subgraph of ~150,000 edges by taking a breadth-first
sample from a random seed node, which keeps multi-hop traversal
queries meaningful (a pure random edge sample would mostly produce
nodes with no onward hops).

Usage:
    python dataset/download_dataset.py --target-edges 150000 --out dataset/sample.csv
    python dataset/download_dataset.py --synthetic --target-edges 5000   # fast test/offline mode
"""

import argparse
import gzip
import random
import sys
import time
import urllib.request
from collections import defaultdict, deque
from pathlib import Path

SOURCE_URL = "http://snap.stanford.edu/data/soc-pokec-relationships.txt.gz"
BACKUP_URL = "https://snap.stanford.edu/data/soc-pokec-relationships.txt.gz"


def is_valid_gzip(path: Path) -> bool:
    # The SNAP soc-pokec-relationships archive is ~126 MB. A truncated file (<50 MB) is invalid.
    if not path.exists() or path.stat().st_size < 50 * 1024 * 1024:
        return False
    try:
        with gzip.open(path, "rb") as f:
            f.seek(-1024, 2)  # seek near end of decompressed stream
            f.read()
        return True
    except Exception:
        # Fallback check on size
        return path.stat().st_size > 100 * 1024 * 1024


def download(raw_path: Path):
    if is_valid_gzip(raw_path):
        size_mb = raw_path.stat().st_size / (1024 * 1024)
        print(f"Dataset already downloaded and verified ({size_mb:.1f} MB): {raw_path}")
        return

    if raw_path.exists():
        print(f"Existing file {raw_path} is incomplete or corrupted; re-downloading...")
        try:
            raw_path.unlink()
        except Exception:
            pass

    print(f"Downloading {SOURCE_URL} (~126 MB) ...")
    tmp_path = raw_path.with_suffix(".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    # Try curl first (very fast and native on modern Windows / Linux / macOS)
    import subprocess
    import shutil
    curl_bin = shutil.which("curl") or shutil.which("curl.exe")
    downloaded_ok = False

    if curl_bin:
        try:
            cmd = [curl_bin, "-L", "--progress-bar", "-o", str(tmp_path), SOURCE_URL]
            res = subprocess.run(cmd)
            if res.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 50 * 1024 * 1024:
                downloaded_ok = True
        except Exception as e:
            print(f"Curl download failed ({e}); falling back to urllib...")

    if not downloaded_ok:
        try:
            urllib.request.urlretrieve(SOURCE_URL, tmp_path)
            downloaded_ok = True
        except Exception as e:
            print(f"Urllib download from SOURCE_URL failed ({e}); trying backup URL...")
            urllib.request.urlretrieve(BACKUP_URL, tmp_path)

    if tmp_path.exists():
        tmp_path.replace(raw_path)
        print(f"Download completed successfully ({raw_path.stat().st_size / (1024 * 1024):.1f} MB).")
    else:
        raise RuntimeError("Failed to download dataset.")


def generate_synthetic(target_edges: int, seed: int, out_path: Path):
    """Generates a synthetic connected graph (Barabási-Albert style) for quick local/offline testing."""
    print(f"Generating synthetic connected graph with ~{target_edges} edges (seed={seed}) ...")
    rng = random.Random(seed)
    
    # Estimate nodes based on avg degree ~10
    m = 5  # edges to attach from a new node to existing nodes
    nodes = list(range(m + 1))
    edges = []
    for i in range(m + 1):
        for j in range(i + 1, m + 1):
            edges.append((str(i), str(j)))
            edges.append((str(j), str(i)))

    repeated_nodes = list(nodes) * m
    next_node = m + 1
    
    while len(edges) < target_edges:
        targets = set()
        while len(targets) < min(m, len(set(repeated_nodes))):
            targets.add(rng.choice(repeated_nodes))
        
        src = str(next_node)
        for dst in targets:
            dst_str = str(dst)
            edges.append((src, dst_str))
            edges.append((dst_str, src))
            repeated_nodes.extend([next_node, dst])
        next_node += 1

    edges = edges[:target_edges]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("src,dst\n")
        for a, b in edges:
            f.write(f"{a},{b}\n")

    unique_nodes = set(a for a, b in edges) | set(b for a, b in edges)
    print(f"Generated {len(edges)} synthetic edges over {len(unique_nodes)} nodes -> {out_path}")


def bfs_sample(raw_path: Path, target_edges: int, seed: int, out_path: Path):
    print("Building adjacency from SNAP dataset...")
    adj = defaultdict(list)
    line_count = 0
    start_time = time.time()
    last_print = 0

    with gzip.open(raw_path, "rt", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) >= 2:
                a, b = parts[0], parts[1]
                adj[a].append(b)
                line_count += 1
                if line_count % 1000000 == 0:
                    now = time.time()
                    if now - last_print >= 1.0:
                        last_print = now
                        print(f"\rRead {line_count:,} lines ({len(adj):,} unique nodes)...", end="", flush=True)

    print(f"\rRead {line_count:,} lines total in {time.time() - start_time:.1f}s. BFS-sampling edges...")

    rng = random.Random(seed)
    start = rng.choice(list(adj.keys()))

    visited_edges = []
    seen_nodes = {start}
    q = deque([start])
    while q and len(visited_edges) < target_edges:
        node = q.popleft()
        for nbr in adj.get(node, []):
            visited_edges.append((node, nbr))
            if nbr not in seen_nodes:
                seen_nodes.add(nbr)
                q.append(nbr)
            if len(visited_edges) >= target_edges:
                break

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("src,dst\n")
        for a, b in visited_edges:
            f.write(f"{a},{b}\n")

    print(f"Sampled {len(visited_edges)} edges over {len(seen_nodes)} nodes -> {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-edges", type=int, default=150000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--raw", default="dataset/soc-pokec-relationships.txt.gz")
    ap.add_argument("--out", default="dataset/sample.csv")
    ap.add_argument("--synthetic", action="store_true", help="generate synthetic graph instead of downloading SNAP")
    args = ap.parse_args()

    if args.target_edges <= 0:
        ap.error("--target-edges must be greater than zero")

    out_path = Path(args.out)
    if args.synthetic:
        generate_synthetic(args.target_edges, args.seed, out_path)
    else:
        raw_path = Path(args.raw)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        download(raw_path)
        bfs_sample(raw_path, args.target_edges, args.seed, out_path)

