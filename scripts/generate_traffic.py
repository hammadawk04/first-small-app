"""Generate realistic traffic against the Todo API (normal requests and a few errors).

Usage:
    python scripts/generate_traffic.py                 # 2 minutes against 127.0.0.1:8000
    python scripts/generate_traffic.py --duration 300  # 5 minutes
    python scripts/generate_traffic.py --url http://localhost:8000 --rps 10

Only the Python standard library is used, so no install is needed.
"""

import argparse
import json
import random
import time
import urllib.error
import urllib.request
from collections import Counter

TITLES = [
    "Write Dockerfile", "Configure Prometheus", "Build Grafana dashboard",
    "Ship logs to Loki", "Write the report", "Take screenshots", "Fix pipeline",
]


def call(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        return e.code, None


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--duration", type=int, default=120, help="seconds to run")
    p.add_argument("--rps", type=float, default=5, help="requests per second")
    args = p.parse_args()

    base = args.url.rstrip("/")
    status, health = call(base, "GET", "/health")
    print(f"health: {status} {health}")

    stats: Counter = Counter()
    ids: list[int] = []
    end = time.time() + args.duration
    while time.time() < end:
        r = random.random()
        if r < 0.30:                                   # create
            s, body = call(base, "POST", "/todos", {"title": random.choice(TITLES)})
            if s == 201:
                ids.append(body["id"])
            label = "POST /todos"
        elif r < 0.65:                                 # list
            s, _ = call(base, "GET", "/todos" + random.choice(["", "?done=true", "?done=false"]))
            label = "GET /todos"
        elif r < 0.80 and ids:                         # complete
            s, _ = call(base, "PATCH", f"/todos/{random.choice(ids)}", {"done": True})
            label = "PATCH /todos/{id}"
        elif r < 0.88 and ids:                         # delete
            todo_id = ids.pop(random.randrange(len(ids)))
            s, _ = call(base, "DELETE", f"/todos/{todo_id}")
            label = "DELETE /todos/{id}"
        elif r < 0.94:                                 # 404: unknown id
            s, _ = call(base, "DELETE", f"/todos/{random.randint(10_000, 99_999)}")
            label = "DELETE unknown id"
        else:                                          # 422: invalid body
            s, _ = call(base, "POST", "/todos", {"title": ""})
            label = "POST invalid"
        stats[f"{label} -> {s}"] += 1
        time.sleep(1 / args.rps)

    print("\nRequests sent:")
    for key, n in sorted(stats.items()):
        print(f"  {n:5d}  {key}")


if __name__ == "__main__":
    main()
