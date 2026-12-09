"""Prometheus metrics exposed on GET /metrics."""

from prometheus_client import Counter, Gauge, Histogram, Info

REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests handled, by method, route template and status code.",
    ["method", "path", "status"],
)

LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds, by method and route template.",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "HTTP requests currently being processed.",
)

TODO_ITEMS = Gauge(
    "todo_items",
    "Number of todo items currently stored, by state.",
    ["state"],
)

APP_INFO = Info("todo_app", "Static information about the running application.")
