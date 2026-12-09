"""Runtime settings, read from environment variables (12-factor style)."""

import os
from dataclasses import dataclass


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    service_name: str = os.getenv("SERVICE_NAME", "todo-api")
    student_name: str = os.getenv("STUDENT_NAME", "Hammadahamane Alousseyna")
    student_id: str = os.getenv("STUDENT_ID", "20222022769")
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    # Probability (0..1) that POST /todos fails with a simulated storage error.
    # Used to produce real error logs / 5xx metrics for the demo. 0 disables it.
    failure_rate: float = _float("FAILURE_RATE", 0.0)
    # Random extra latency (0..MAX_JITTER_MS) added to GET /todos, so the
    # response-time panel and the "slow responses" alert have something to show.
    max_jitter_ms: float = _float("MAX_JITTER_MS", 0.0)


settings = Settings()
