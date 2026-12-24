#!/usr/bin/env python3
"""Generate realistic synthetic authentication events for the local ELK demo."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERS = ("akshat", "rahul", "maya", "sam", "devops", "admin", "test", "guest")
NORMAL_IPS = ("192.168.1.10", "192.168.1.15", "192.168.1.20", "10.0.0.24")
BURSTS = (
    ("45.33.22.11", 17, 12),
    ("103.21.44.5", 4, 10),
)


def build_log(hours: int, seed: int | None = None) -> str:
    if hours < 25:
        raise ValueError("--hours must be at least 25 to cover the last 24 hours")

    rng = random.Random(seed)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = now - timedelta(hours=hours)
    events: list[tuple[datetime, str, str, str, str]] = []

    for hour in range(hours):
        hour_start = start + timedelta(hours=hour)
        for _ in range(rng.randint(7, 13)):
            timestamp = hour_start + timedelta(
                minutes=rng.randint(0, 59), seconds=rng.randint(0, 59)
            )
            failed = rng.random() < 0.12
            action = "LOGIN_FAILED" if failed else "LOGIN_SUCCESS"
            level = "ERROR" if failed else "INFO"
            ip = rng.choice(NORMAL_IPS)
            events.append((timestamp, level, action, rng.choice(USERS), ip))

    # Put two conspicuous bursts inside the last 24 hours, separated in time.
    for ip, hours_ago, count in BURSTS:
        burst_start = now - timedelta(hours=hours_ago, minutes=8)
        for attempt in range(count):
            timestamp = burst_start + timedelta(
                seconds=attempt * 35 + rng.randint(0, 12)
            )
            events.append(
                (timestamp, "ERROR", "LOGIN_FAILED", rng.choice(USERS), ip)
            )

    lines = [
        f"{timestamp.isoformat(timespec='seconds').replace('+00:00', 'Z')} "
        f"{level} {action} user={username} ip={ip}"
        for timestamp, level, action, username, ip in sorted(events)
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hours",
        type=int,
        default=36,
        help="history length to generate (minimum 25; default: 36)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "logs" / "auth.log",
        help="output log path (default: logs/auth.log)",
    )
    parser.add_argument("--seed", type=int, help="optional seed for repeatable logs")
    args = parser.parse_args()

    content = build_log(args.hours, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8", newline="\n")
    print(f"Wrote {content.count(chr(10))} authentication events to {args.output}")


if __name__ == "__main__":
    main()
