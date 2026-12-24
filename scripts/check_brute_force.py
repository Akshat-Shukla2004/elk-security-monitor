#!/usr/bin/env python3
"""Find repeated and unusually spiky failed logins in Elasticsearch."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def search(es_url: str, query: dict[str, Any]) -> dict[str, Any]:
    url = f"{es_url.rstrip('/')}/auth-logs/_search"
    request = urllib.request.Request(
        url,
        data=json.dumps(query).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Elasticsearch search failed at {url}: {exc}") from exc
    if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
        raise RuntimeError(f"Elasticsearch returned an incomplete search: {result}")
    return result


def failed_query(start: str, end: str, size: int = 1000) -> dict[str, Any]:
    return {
        "size": 0,
        "query": {
            "bool": {
                "filter": [
                    {"term": {"login_status": "failed"}},
                    {"range": {"@timestamp": {"gte": start, "lt": end}}},
                ]
            }
        },
        "aggs": {
            "source_ips": {
                "terms": {"field": "source_ip", "size": size},
            }
        },
    }


def buckets(result: dict[str, Any]) -> dict[str, int]:
    values = result.get("aggregations", {}).get("source_ips", {}).get("buckets", [])
    return {str(bucket["key"]): int(bucket["doc_count"]) for bucket in values}


def evaluate(
    current: dict[str, int],
    baseline: dict[str, int],
    window_minutes: int,
    threshold: int,
    baseline_hours: int,
    spike_ratio: float,
) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    baseline_period_minutes = baseline_hours * 60
    for ip, count in sorted(current.items(), key=lambda item: (-item[1], item[0])):
        expected = baseline.get(ip, 0) * window_minutes / baseline_period_minutes
        reasons = []
        if count >= threshold:
            reasons.append("threshold")
        baseline_count = baseline.get(ip, 0)
        exceeds_baseline = (
            baseline_count > 0
            and count >= expected * spike_ratio
        )
        new_source_spike = (
            baseline_count == 0
            and count >= threshold * 2
        )
        if count >= threshold and (exceeds_baseline or new_source_spike):
            reasons.append("spike")
        if reasons:
            alerts.append(
                {
                    "source_ip": ip,
                    "failed_attempts": count,
                    "threshold": threshold,
                    "baseline_expected_in_window": round(expected, 2),
                    "spike_ratio": spike_ratio,
                    "reasons": reasons,
                }
            )
    return alerts


def send_webhook(url: str, payload: dict[str, Any]) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"Webhook returned HTTP {response.status}")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Webhook notification failed: {exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:9200")
    parser.add_argument("--window-minutes", type=int, default=15)
    parser.add_argument("--threshold", type=int, default=5)
    parser.add_argument("--baseline-hours", type=int, default=24)
    parser.add_argument("--spike-ratio", type=float, default=3.0)
    parser.add_argument("--webhook-url", default=os.environ.get("BRUTE_FORCE_WEBHOOK_URL"))
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args()

    if args.window_minutes < 1 or args.threshold < 1:
        parser.error("--window-minutes and --threshold must be positive")
    if args.baseline_hours < 1 or args.spike_ratio <= 0:
        parser.error("--baseline-hours and --spike-ratio must be positive")

    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=args.window_minutes)
    baseline_start = window_start - timedelta(hours=args.baseline_hours)
    try:
        current = buckets(
            search(
                args.url,
                failed_query(
                    window_start.isoformat(), now.isoformat()
                ),
            )
        )
        baseline = buckets(
            search(
                args.url,
                failed_query(
                    baseline_start.isoformat(), window_start.isoformat()
                ),
            )
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    alerts = evaluate(
        current,
        baseline,
        args.window_minutes,
        args.threshold,
        args.baseline_hours,
        args.spike_ratio,
    )
    payload = {
        "checked_at": now.isoformat(),
        "window_minutes": args.window_minutes,
        "threshold": args.threshold,
        "baseline_hours": args.baseline_hours,
        "alerts": alerts,
        "alert_count": len(alerts),
    }
    print(json.dumps(payload, indent=2))

    if alerts:
        try:
            if args.log_file:
                args.log_file.parent.mkdir(parents=True, exist_ok=True)
                with args.log_file.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(payload) + "\n")
            if args.webhook_url:
                send_webhook(args.webhook_url, payload)
        except (OSError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
    return 1 if alerts else 0


if __name__ == "__main__":
    raise SystemExit(main())
