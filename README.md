# Benchmarking CognoDB Cloud Against Four Managed Graph Databases

> **Status of this repo:** the harness below is complete and runnable end-to-end.
> The results tables are intentionally left as `TBD` placeholders — they get
> filled in by actually running `scripts/run_all.sh` against live free-tier
> accounts (see [Running it yourself](#running-it-yourself)). Publishing
> invented numbers here would defeat the point of the exercise.

## 1. What's being compared

| # | Platform | How it's run | Query interface |
|---|---|---|---|
| 1 | **CognoDB Cloud** | Managed, `c0` free tier | Bolt + Cypher (official `neo4j` driver) |
| 2 | **Neo4j AuraDB Free** | Managed, free tier | Bolt + Cypher (official `neo4j` driver) |
| 3 | **Memgraph Cloud** | Managed, free/trial tier | Bolt + Cypher (official `neo4j` driver) |
| 4 | **ArangoDB Oasis** | Managed, free trial | AQL (`python-arango`) |
| 5 | **FalkorDB Cloud** | Managed, free tier | Cypher over Redis protocol (`falkordb` client) |

**Why these five:** CognoDB and Aura are both Bolt/Cypher, which makes the
"same logical query" requirement literal — the exact same Cypher string runs
against both. Memgraph adds a third Bolt-compatible engine but with a
different storage engine underneath (in-memory vs. disk-backed), which is
useful for the analysis section. ArangoDB is included as a genuinely
different data model (multi-model, AQL) to see whether the comparison holds
up outside the Cypher ecosystem. FalkorDB Cloud is the fifth: a fourth
Cypher-speaking engine, but built on Redis rather than a native graph
storage engine, which makes it a useful data point for the analysis section
— same query language and same schema as CognoDB/Aura/Memgraph, so any
latency gap is attributable to the storage engine rather than the query
dialect. It has a genuine managed free tier, so no self-hosting or Docker
is required for any platform in this comparison.

## 2. Fairness / resource parity

Every platform is sized to fit within CognoDB's free-tier envelope:
**0.5 vCPU (burstable), 256 MB RAM, 1 GB disk.**

| Platform | Advertised specs (fill in from each platform's pricing page at run time) |
|---|---|
| CognoDB | Burstable 0.5 vCPU, 256 MB RAM, 1 GB disk (given in the assignment) |
| Neo4j AuraDB Free | `TBD — verify at neo4j.com/pricing` |
| Memgraph Cloud | `TBD — verify at memgraph.com/pricing` |
| ArangoDB Oasis | `TBD — verify at arangodb.com/pricing` |
| FalkorDB Cloud | Free tier: 100 MB RAM cap (max graph dataset size is also 100 MB, since FalkorDB is in-memory) — verify current vCPU/storage at falkordb.com/pricing before the run |

**Note:** FalkorDB's 100 MB free-tier cap is smaller than CognoDB's stated
256 MB, which means FalkorDB — not CognoDB — is actually the smallest tier
in this comparison. The dataset (~150k edges, see section 3) should be
sized against FalkorDB's 100 MB ceiling, not CognoDB's; if the sampled
dataset doesn't fit, shrink `--target-edges` in `download_dataset.py`
until it does, and record the final size actually used. Also note:
FalkorDB Cloud free instances idle-stop after 1 day and are deleted after
7 days with no backups — don't leave the run for later in the 48-hour
window than necessary.

If any managed free tier's actual specs turn out to exceed CognoDB's, that's
recorded here as a caveat rather than hidden — see [Caveats](#7-honest-caveats).

## 3. Dataset

**Source:** [SNAP soc-Pokec social network](https://snap.stanford.edu/data/soc-Pokec.html)
(`soc-pokec-relationships.txt.gz`), a directed "friend of" edge list, ~1.6M
nodes / ~30M edges in full.

**Sampling method:** `dataset/download_dataset.py` takes a breadth-first
sample from a fixed random seed node until it collects a target edge count
(default 150,000). A BFS sample (rather than a uniform random edge sample)
keeps the resulting subgraph connected enough that 2-hop and 3-hop
traversals return real results instead of mostly dead ends.

**Schema loaded into every platform:**
- Nodes: label `Node`, properties `id` (string) and `group` (int, 0-19,
  deterministically derived from `id` via md5 — a synthetic categorical
  attribute so the indexed-lookup and aggregation workloads have something
  to filter/group on).
- Edges: relationship type `FOLLOWS`, directed, no properties.

Run `python dataset/download_dataset.py && python dataset/prepare_dataset.py`
to regenerate `dataset/nodes.csv`, `dataset/edges.csv`, and
`dataset/manifest.json` (which records the exact node/edge counts actually
sampled — paste those numbers here once generated):

- Node count: `TBD`
- Edge count: `TBD`

## 4. Architecture of the harness

```
adapters/          One class per query dialect (bolt_adapter.py covers
                    CognoDB + Aura + Memgraph since all three speak Bolt/
                    Cypher; arango_adapter.py for AQL; falkordb_adapter.py
                    for FalkorDB Cloud, which also speaks Cypher but over
                    the Redis protocol via the `falkordb` client). All
                    implement the same abstract interface
                    (adapters/base.py) so the benchmark code never
                    branches on platform.
config/databases.yaml   Per-platform config: which adapter, which env
                         vars hold credentials, advertised specs. No
                         secrets — credentials are read from .env.
dataset/            Download + BFS-sample + prepare the SNAP data into
                    a platform-agnostic nodes.csv / edges.csv.
loaders/load_data.py    Batched load into one platform, timed.
bench/run_benchmark.py  1/2/3-hop traversal, point lookup, indexed
                         lookup, aggregation — >=100 iterations after
                         warm-up, p50/p95 reported.
bench/concurrency.py    Mixed read/write throughput at configurable
                         client concurrency (default sweep: 1/10/40).
bench/report.py         Aggregates every results/*.json into the
                         markdown tables below.
scripts/run_all.sh      Runs the whole pipeline for every platform in
                         config/databases.yaml, one command.
```

All five platforms are managed cloud free tiers — nothing in this repo
requires Docker or a local database install.

## 5. Running it yourself

```bash
git clone <this-repo>
cd cognodb-benchmark
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Fill in .env with your own free-tier credentials for each managed
# platform (sign-up links below). Never commit .env.

# CognoDB:      https://console.cognodb.com/signup
# Neo4j Aura:   https://console.neo4j.io
# Memgraph:     https://memgraph.com/cloud
# ArangoDB:     https://cloud.arangodb.com  (Oasis free trial)
# FalkorDB:     https://app.falkordb.cloud  (free tier)

python dataset/download_dataset.py --target-edges 150000
python dataset/prepare_dataset.py

bash scripts/run_all.sh                  # loads + benchmarks every platform
python bench/report.py > results/RESULTS.md
```

Total runtime is dominated by the concurrency sweeps (default: 3 levels x
20s x 5 platforms = 5 minutes) plus load time, which scales with each free
tier's actual throughput — budget roughly 30-60 minutes end-to-end, plus
time up front to sign up for all four managed comparison platforms.

To run a single platform instead of all five:

```bash
python loaders/load_data.py --platform cognodb
python bench/run_benchmark.py --platform cognodb --iterations 150
python bench/concurrency.py --platform cognodb --clients 1 10 40
```

## 6. Results

*(Generated by `python bench/report.py`, which reads every `results/*.json`
file. Run the pipeline above, then replace this section with the output of
that command. Tables below show the expected shape.)*

### 6.1 Data loading

| Platform | Nodes | Relationships | Nodes/s | Rels/s | Total load time |
|---|---|---|---|---|---|
| CognoDB | TBD | TBD | TBD | TBD | TBD |
| Neo4j AuraDB Free | TBD | TBD | TBD | TBD | TBD |
| Memgraph Cloud | TBD | TBD | TBD | TBD | TBD |
| ArangoDB Oasis | TBD | TBD | TBD | TBD | TBD |
| FalkorDB Cloud | TBD | TBD | TBD | TBD | TBD |

### 6.2 Traversal latency (p50 / p95, ms)

| Platform | 1-hop p50 | 1-hop p95 | 2-hop p50 | 2-hop p95 | 3-hop p50 | 3-hop p95 |
|---|---|---|---|---|---|---|
| CognoDB | TBD | TBD | TBD | TBD | TBD | TBD |
| Neo4j AuraDB Free | TBD | TBD | TBD | TBD | TBD | TBD |
| Memgraph Cloud | TBD | TBD | TBD | TBD | TBD | TBD |
| ArangoDB Oasis | TBD | TBD | TBD | TBD | TBD | TBD |
| FalkorDB Cloud | TBD | TBD | TBD | TBD | TBD | TBD |

### 6.3 Lookups (p50 / p95, ms)

| Platform | Point p50 | Point p95 | Indexed p50 | Indexed p95 | Indexed properties |
|---|---|---|---|---|---|
| CognoDB | TBD | TBD | TBD | TBD | `Node.id`, `Node.group` |
| Neo4j AuraDB Free | TBD | TBD | TBD | TBD | `Node.id`, `Node.group` |
| Memgraph Cloud | TBD | TBD | TBD | TBD | `Node.id`, `Node.group` |
| ArangoDB Oasis | TBD | TBD | TBD | TBD | `nodes.node_id`, `nodes.group` |
| FalkorDB Cloud | TBD | TBD | TBD | TBD | `Node.id`, `Node.group` |

### 6.4 Aggregation (p50 / p95, ms)

| Platform | p50 (ms) | p95 (ms) |
|---|---|---|
| CognoDB | TBD | TBD |
| Neo4j AuraDB Free | TBD | TBD |
| Memgraph Cloud | TBD | TBD |
| ArangoDB Oasis | TBD | TBD |
| FalkorDB Cloud | TBD | TBD |

### 6.5 Mixed read/write concurrency sweep (20% writes)

| Platform | 1 client QPS | 10 clients QPS | 40 clients QPS |
|---|---|---|---|
| CognoDB | TBD | TBD | TBD |
| Neo4j AuraDB Free | TBD | TBD | TBD |
| Memgraph Cloud | TBD | TBD | TBD |
| ArangoDB Oasis | TBD | TBD | TBD |
| FalkorDB Cloud | TBD | TBD | TBD |

### 6.6 Footprint

| Platform | Observed |
|---|---|
| CognoDB | TBD — CognoDB's stats surface, if any, or "not observable" |
| Neo4j AuraDB Free | TBD |
| Memgraph Cloud | TBD |
| ArangoDB Oasis | TBD |
| FalkorDB Cloud | Not observable via Cypher — check the FalkorDB Cloud dashboard for memory usage |

## 7. Honest caveats

*(Fill in as they're encountered during the actual run — this list should
grow, not shrink, as you find real issues. Examples of the kind of thing
that belongs here:)*

- Free-tier throttling: note if any platform visibly rate-limits or
  degrades under the 40-client concurrency sweep.
- Network variance: which region each managed instance was provisioned in,
  and the client machine's region — cross-region calls will dominate
  latency numbers if they aren't matched.
- Query-language differences: ArangoDB's AQL traversal syntax
  (`FOR v IN 1..1 OUTBOUND ...`) and FalkorDB's Cypher-over-Redis dialect
  aren't byte-for-byte equivalents of Neo4j/CognoDB/Aura Cypher — note any
  place a "same logical query" had to be approximated per dialect, and
  whether FalkorDB's Redis-backed engine behaves differently under
  concurrent writes than the other four.
- Any failed runs, timeouts, or platforms that couldn't be provisioned
  within the free tier as advertised.
- Cold-start numbers, if measured separately from warm numbers.

## 8. Analysis

*(Write 3-6 paragraphs here once the numbers are in, covering: which
platform was fastest/slowest per workload category and a plausible
root cause — e.g. in-memory vs. disk-backed storage engines, index
implementation differences, network hop to the managed instance's
region, driver overhead differences between Bolt/AQL/Redis protocols. Call out
anywhere the numbers surprised you and why. Explicitly avoid crowning an
overall "winner" — the assignment is about methodology, not a verdict.)*

## 9. Reproducibility notes

- All queries are parameterized (no string-built Cypher/AQL) to
  avoid injection and to let each database's query planner cache plans.
- The dataset sample is deterministic given the same seed (`--seed 42`,
  the default), so re-running `download_dataset.py` + `prepare_dataset.py`
  reproduces the identical node/edge set.
- All dependencies are pinned in `requirements.txt`.
- `scripts/run_all.sh` is the single entry point that reproduces every
  number in this README from a clean checkout plus a filled-in `.env`.

## 10. License

MIT — see `LICENSE`.
