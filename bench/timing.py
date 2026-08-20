import time
import statistics


def percentile(data, pct):
    if not data:
        return None
    data = sorted(data)
    k = (len(data) - 1) * (pct / 100)
    f, c = int(k), min(int(k) + 1, len(data) - 1)
    if f == c:
        return data[f]
    return data[f] + (data[c] - data[f]) * (k - f)


def time_calls(fn, args_iter, warmup=10):
    """Runs fn(arg) for each arg in args_iter, discarding the first
    `warmup` calls, and returns latency stats in milliseconds."""
    args = list(args_iter)
    warm, measured = args[:warmup], args[warmup:]

    for a in warm:
        try:
            fn(a)
        except Exception:
            pass

    latencies_ms = []
    errors = 0
    for a in measured:
        t0 = time.perf_counter()
        try:
            fn(a)
        except Exception as e:
            errors += 1
            continue
        latencies_ms.append((time.perf_counter() - t0) * 1000)

    return {
        "n": len(measured),
        "errors": errors,
        "p50_ms": round(percentile(latencies_ms, 50), 3) if latencies_ms else None,
        "p95_ms": round(percentile(latencies_ms, 95), 3) if latencies_ms else None,
        "mean_ms": round(statistics.mean(latencies_ms), 3) if latencies_ms else None,
        "min_ms": round(min(latencies_ms), 3) if latencies_ms else None,
        "max_ms": round(max(latencies_ms), 3) if latencies_ms else None,
    }
