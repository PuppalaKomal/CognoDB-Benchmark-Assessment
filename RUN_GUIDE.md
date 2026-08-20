# Complete Execution Guide: CognoDB Graph Benchmark

This guide provides step-by-step instructions to configure, prepare datasets, run benchmarks, and analyze results for **CognoDB Cloud** and comparison platforms (**Neo4j AuraDB Free**, **Memgraph Cloud**, **ArangoDB Oasis**, and **FalkorDB Cloud**).

---

## 1. Project Overview & Workflow

The benchmark evaluates 5 managed graph databases across standard graph workloads under identical resource constraints:
1. **Data Ingestion Throughput:** Bulk node and edge ingestion speed (`nodes/sec`, `rels/sec`, `total time`).
2. **Read Latency Workloads:**
   - 1-hop, 2-hop, and 3-hop neighbor traversals (p50 / p95 latency in ms).
   - Point lookup by node ID.
   - Indexed lookup by group property.
   - Global aggregation (group-by / count over relationships).
3. **Concurrent Read/Write Throughput:** Mixed 80% read / 20% write transactions across 1, 10, and 40 concurrent clients.
4. **Report Generation:** Automated compilation into structured Markdown tables.

---

## 2. Environment Setup

### 2.1 Activate Virtual Environment
Open PowerShell or your terminal in the repository directory:

```powershell
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# Linux / macOS / Git Bash
source .venv/bin/activate
```

If dependencies ever need to be reinstalled:
```bash
pip install -r requirements.txt
```

### 2.2 Configure Connection Credentials (`.env`)
Copy `.env.example` to `.env` (if not already done) and fill in your cloud database credentials:

```ini
# CognoDB Cloud (Bolt / Cypher)
COGNODB_URI=bolt://<your-cognodb-host>:7687
COGNODB_USER=neo4j
COGNODB_PASSWORD=<your-cognodb-password>

# Neo4j AuraDB Free (Optional)
AURA_URI=neo4j+s://<aura-id>.databases.neo4j.io
AURA_USER=neo4j
AURA_PASSWORD=<your-aura-password>

# Memgraph Cloud (Optional)
MEMGRAPH_URI=bolt://<memgraph-host>:7687
MEMGRAPH_USER=
MEMGRAPH_PASSWORD=

# ArangoDB Oasis (Optional)
ARANGO_HOSTS=https://<oasis-endpoint>:8529
ARANGO_USER=root
ARANGO_PASSWORD=<your-arango-password>

# FalkorDB Cloud (Optional)
FALKORDB_HOST=<falkordb-host>
FALKORDB_PORT=6379
FALKORDB_PASSWORD=<your-falkordb-password>
```

> **Note:** You only need to provide credentials for the database(s) you are actively benchmarking.

---

## 3. Dataset Preparation Options

The project gives you three flexible options for preparing the dataset:

### Option A: Upload / Import via GUI Popup Window (Recommended)
Simply run:
```powershell
python dataset/import_custom_dataset.py
```
This opens a visual pop-up dialog with two primary actions:
- **📁 Upload Dataset (Manual):** Opens a file browser to pick your custom CSV, TSV, or TXT edge list. It automatically processes and registers the dataset.
- **✅ Have Dataset (Verify Existing):** Verifies that `dataset/nodes.csv` and `dataset/edges.csv` are in place and reports current node/edge totals.
- **⚡ Generate Synthetic Dataset:** Instant one-click generation for quick testing.

You can also run via CLI flags:
```powershell
# Directly import a file without GUI:
python dataset/import_custom_dataset.py --file path/to/your_edges.csv

# Limit the number of imported edges:
python dataset/import_custom_dataset.py --file path/to/your_edges.csv --max-edges 50000

# Separate nodes and edges files:
python dataset/import_custom_dataset.py --nodes-file path/to/nodes.csv --edges-file path/to/edges.csv
```

---

### Option B: Quick Synthetic Generation (Instant / Offline)
Generate a synthetic connected graph without downloading external files:

```powershell
python dataset/download_dataset.py --synthetic --target-edges 10000
python dataset/prepare_dataset.py
```

---

### Option C: Stanford SNAP Pokec Dataset (Standard 150,000 Edges)
Downloads the SNAP Pokec social network dataset (~126 MB) and performs a breadth-first search (BFS) sample from a random seed node:

```powershell
python dataset/download_dataset.py --target-edges 150000
python dataset/prepare_dataset.py
```

---

## 4. Running the Benchmark

### Method 1: Automated Single-Command Run (Recommended)

Run the full pipeline (data loading, read workloads, concurrency sweep, report) using `scripts/run_all.py`:

```powershell
# Benchmark a single platform (e.g. CognoDB):
python scripts/run_all.py --platform cognodb

# Benchmark all platforms defined in config/databases.yaml:
python scripts/run_all.py

# Benchmark with a quick synthetic test dataset:
python scripts/run_all.py --platform cognodb --synthetic --target-edges 5000

# Skip data loading if already loaded:
python scripts/run_all.py --platform cognodb --skip-load
```

#### Windows PowerShell Script:
```powershell
.\scripts\run_all.ps1 -Platform cognodb
```

---

### Method 2: Step-by-Step Manual Run

You can also run each stage individually:

#### Step 1: Load Data
Loads `dataset/nodes.csv` and `dataset/edges.csv` in batches and creates property indexes:
```powershell
python loaders/load_data.py --platform cognodb

# To customize batch size for free-tier resource tuning:
python loaders/load_data.py --platform cognodb --batch-size 25
```
*Output JSON is saved to: `results/<platform>_load.json`*

---

#### Step 2: Run Read Workloads
Runs 1/2/3-hop traversals, point lookups, indexed lookups, and aggregations (150 iterations each, p50/p95 latency):
```powershell
python bench/run_benchmark.py --platform cognodb --iterations 150 --warmup 20
```
*Output JSON is saved to: `results/<platform>_workloads.json`*

---

#### Step 3: Run Concurrency Sweep
Runs sustained mixed read/write workloads (20% writes) across 1, 10, and 40 concurrent client threads:
```powershell
python bench/concurrency.py --platform cognodb --clients 1 10 40 --duration 20 --write-ratio 0.2
```
*Output JSON is saved to: `results/<platform>_concurrency.json`*

---

## 5. Generating & Viewing the Report

Aggregate all recorded JSON benchmark files into a clean Markdown summary report:

```powershell
python bench/report.py > results/RESULTS.md
```

Open `results/RESULTS.md` or copy its tables into the `Results` section of `README.md`.

---

## 6. Directory Structure & Key Files

```
├── adapters/
│   ├── base.py                 # Abstract base class for all adapters
│   ├── bolt_adapter.py         # Bolt/Cypher adapter (CognoDB, Aura, Memgraph)
│   ├── arango_adapter.py       # AQL adapter (ArangoDB Oasis)
│   └── falkordb_adapter.py     # Redis Cypher adapter (FalkorDB Cloud)
├── bench/
│   ├── run_benchmark.py        # Read workloads benchmark runner
│   ├── concurrency.py          # Multi-threaded concurrent throughput sweep
│   ├── timing.py               # Statistical timing utilities (p50, p95, mean)
│   └── report.py               # Markdown report compiler
├── config/
│   └── databases.yaml          # Database connection mappings and batch configurations
├── dataset/
│   ├── import_custom_dataset.py # Manual dataset upload & ingestion tool
│   ├── download_dataset.py     # SNAP downloader and synthetic graph generator
│   └── prepare_dataset.py      # Normalizes edges/nodes into CSV format + manifest
├── loaders/
│   └── load_data.py            # Timed batch data loader with index creation
├── results/                    # Generated JSON metrics and RESULTS.md
├── scripts/
│   ├── run_all.py              # Cross-platform Python pipeline runner
│   ├── run_all.ps1             # PowerShell runner for Windows
│   └── run_all.sh              # Bash runner
├── .env                        # Connection credentials (not committed)
├── requirements.txt            # Python dependencies
└── RUN_GUIDE.md                # This complete guide
```

---

## 7. Troubleshooting & Common Issues

| Issue | Cause | Solution |
|---|---|---|
| `Missing required env var COGNODB_...` | `.env` file does not have the platform credentials | Add required credentials to `.env` |
| `OutOfTimeError` or query timeout during load | Free tier 0.5 vCPU CPU burst limit reached | Lower batch size: `python loaders/load_data.py --platform cognodb --batch-size 25` |
| Connection timeout on `verify_connectivity` | Database instance is paused or hostname is invalid | Resume/unpause instance in cloud console and check `.env` URI |
| Slow SNAP dataset download | Stanford server bandwidth limitations | Use `--synthetic` mode or use `import_custom_dataset.py` to supply a custom file |
