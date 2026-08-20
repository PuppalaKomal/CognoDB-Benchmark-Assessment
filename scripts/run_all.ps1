# End-to-end PowerShell script for CognoDB Benchmark on Windows
# Usage:
#   .\scripts\run_all.ps1
#   .\scripts\run_all.ps1 -Platform cognodb

param (
    [string]$Platform = "",
    [int]$TargetEdges = 150000,
    [switch]$Synthetic
)

$ErrorActionPreference = "Continue"

# Load .env if present
if (Test-Path ".env") {
    Get-Content ".env" | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            $name = $parts[0].Trim()
            $val = $parts[1].Trim()
            [Environment]::SetEnvironmentVariable($name, $val, "Process")
        }
    }
}

# 1. Dataset
if (-not (Test-Path "dataset/nodes.csv") -or $Synthetic) {
    Write-Host "== Preparing dataset ==" -ForegroundColor Cyan
    if ($Synthetic) {
        python dataset/download_dataset.py --synthetic --target-edges $TargetEdges
    } else {
        python dataset/download_dataset.py --target-edges $TargetEdges
    }
    python dataset/prepare_dataset.py
}

# 2. Platforms
if ($Platform) {
    $platforms = @($Platform)
} else {
    $platforms = @("cognodb", "neo4j_aura_free", "memgraph_cloud", "arangodb_oasis", "falkordb_cloud")
}

foreach ($p in $platforms) {
    Write-Host "`n========================================" -ForegroundColor Green
    Write-Host " Benchmarking Platform: $p" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Green

    Write-Host "== [$p] Loading ==" -ForegroundColor Yellow
    python loaders/load_data.py --platform $p

    Write-Host "== [$p] Workloads ==" -ForegroundColor Yellow
    python bench/run_benchmark.py --platform $p --iterations 150 --warmup 20

    Write-Host "== [$p] Concurrency sweep ==" -ForegroundColor Yellow
    python bench/concurrency.py --platform $p --clients 1 10 40 --duration 20 --write-ratio 0.2
}

# 3. Report
Write-Host "`n== Generating report ==" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "results" | Out-Null
python bench/report.py > results/RESULTS.md
Write-Host "Wrote results/RESULTS.md" -ForegroundColor Green
