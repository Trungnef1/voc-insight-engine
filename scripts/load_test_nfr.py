"""RFP NFR 03 Load & Latency Benchmark (5 concurrent sessions, 200 interactions, p95 <= 3.0s).

Usage:
    python scripts/load_test_nfr.py --url http://127.0.0.1:8080 --sessions 5 --interactions 200
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import time
import urllib.request
from collections import defaultdict


def login(base_url: str, username: str, password: str) -> str:
    req = urllib.request.Request(
        f"{base_url}/api/auth/login",
        data=json.dumps({"username": username, "password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))["token"]


def timed_get(base_url: str, path: str, token: str) -> tuple[str, float, int]:
    t0 = time.perf_counter()
    req = urllib.request.Request(
        f"{base_url}{path}",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
            return path, (time.perf_counter() - t0) * 1000.0, resp.status
    except Exception:
        return path, (time.perf_counter() - t0) * 1000.0, 599


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, math.ceil((pct / 100.0) * len(s)) - 1))
    return round(s[k], 2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--sessions", type=int, default=5)
    parser.add_argument("--interactions", type=int, default=200)
    args = parser.parse_args()

    base = args.url.rstrip("/")
    token = login(base, "admin", "demo123")
    endpoints = [
        "/api/overview",
        "/api/explorer?page=1&page_size=20",
        "/api/review/queue?mode=needs_review&limit=20",
        "/api/reports",
        "/api/governance",
    ]

    tasks = [endpoints[i % len(endpoints)] for i in range(args.interactions)]
    latencies: list[float] = []
    by_op: dict[str, list[float]] = defaultdict(list)
    failures = 0

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.sessions) as pool:
        futs = [pool.submit(timed_get, base, ep, token) for ep in tasks]
        for f in concurrent.futures.as_completed(futs):
            ep, ms, status = f.result()
            latencies.append(ms)
            by_op[ep].append(ms)
            if status != 200:
                failures += 1
    total_s = round(time.perf_counter() - t_start, 2)

    p50 = percentile(latencies, 50)
    p95 = percentile(latencies, 95)
    p99 = percentile(latencies, 99)

    print(f"=== RFP NFR 03 Workspace Load Test ({args.sessions} concurrent sessions, {args.interactions} interactions) ===")
    print(f"Total elapsed: {total_s}s | Failures: {failures}/{args.interactions}")
    print(f"Overall latency: p50={p50}ms | p95={p95}ms | p99={p99}ms (Target NFR 03: p95 <= 3000ms)")
    for ep, vals in sorted(by_op.items()):
        print(f"  {ep:<44} n={len(vals):3d}  p50={percentile(vals,50):6.1f}ms  p95={percentile(vals,95):6.1f}ms")

    passed = failures == 0 and p95 <= 3000.0
    print(f"NFR 03 VERDICT: {'PASS' if passed else 'FAIL'}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
