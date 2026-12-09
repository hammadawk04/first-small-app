# Todo API: Package, Deploy and Observe

ESOF401 Software Deployment and Maintenance: final assignment.

**Student:** Hammadahamane Alousseyna, **Student ID:** 20222022769

A small **FastAPI** to-do service that is **packaged with Docker**, **built, tested and published by GitHub Actions**, **monitored with Prometheus + Grafana**, and has its **logs collected in Grafana Loki** (the bonus tool).

| Phase | Tool | Config file |
|---|---|---|
| Packaging | Docker Engine + Compose | `Dockerfile`, `docker-compose.yml` |
| Deployment (CI/CD) | GitHub Actions → GitHub Container Registry | `.github/workflows/ci-cd.yml` |
| Monitoring | Prometheus + Grafana | `observability/prometheus/*.yml`, `observability/grafana/**` |
| Logging (bonus) | Grafana Loki + Grafana Alloy (collector) | `observability/loki/loki-config.yml`, `observability/alloy/config.alloy` |

## Architecture

![Architecture](docs/architecture.png)

The same diagram in Mermaid, which GitHub renders:

```mermaid
flowchart LR
  dev[Developer] -- git push --> gh[GitHub repo]
  gh --> gha[GitHub Actions<br/>build → test → package]
  gha -- docker push --> ghcr[(ghcr.io image)]

  subgraph compose[docker compose]
    api[todo-api<br/>FastAPI :8000]
    prom[Prometheus :9090]
    alloy[Grafana Alloy]
    loki[Loki :3100]
    graf[Grafana :3000]
  end

  user[Traffic generator / user] -- HTTP --> api
  prom -- scrape /metrics every 5s --> api
  api -- JSON logs on stdout --> alloy
  alloy -- push --> loki
  graf -- PromQL --> prom
  graf -- LogQL --> loki
```

## The application

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Status, version, uptime, number of todos |
| GET | `/todos?done=true\|false` | List todos (optional filter) |
| POST | `/todos` | Create a todo: `{"title": "..."}` |
| PATCH | `/todos/{id}` | Update title and/or `done` |
| DELETE | `/todos/{id}` | Delete a todo |
| GET | `/metrics` | Prometheus metrics |

Interactive API docs: <http://localhost:8000/docs>

* **Logs** are one JSON object per line on stdout with `timestamp`, `level` (info / warning / error), `message`, `student` and request fields (`method`, `path`, `status`, `duration_ms`).
  * `info`: successful requests, todo created/updated/deleted
  * `warning`: 4xx (todo not found, invalid body)
  * `error`: 5xx with the stack trace
* **Metrics**: `http_requests_total`, `http_request_duration_seconds` (histogram), `http_requests_in_progress`, `todo_items{state}`, `todo_app_info`.
* **Demo fault injection**: `FAILURE_RATE` makes that fraction of `POST /todos` fail with a simulated 500, and `MAX_JITTER_MS` adds random latency to `GET /todos`. Both default to 0 in the image. Compose sets 5% and 400 ms so the dashboard and alerts have something to show.

## Quick start (whole stack)

Requirements: Docker Desktop (or Docker Engine + Compose v2), 8 GB RAM.

```bash
git clone https://github.com/hammadawk04/first-small-app.git
cd first-small-app
cp .env.example .env          # then edit STUDENT_NAME, STUDENT_ID, GRAFANA_ADMIN_PASSWORD
docker compose up -d --build
docker compose ps             # all services "running", todo-api "healthy"
```

Generate traffic (normal requests plus some 404, 422 and 500 errors):

```bash
python scripts/generate_traffic.py --duration 180
```

Then open:

| What | URL | Notes |
|---|---|---|
| API docs | <http://localhost:8000/docs> | |
| Grafana dashboard | <http://localhost:3000> | login from `.env` (default `admin` / `admin`), opens **Todo API - Deploy & Observe (ESOF401)** |
| Prometheus targets | <http://localhost:9090/targets> | `todo-api` should be **UP** |
| Prometheus alerts | <http://localhost:9090/alerts> | `TodoApiHighErrorRate`, `TodoApiSlowResponses`, `TodoApiDown` |
| Alloy pipeline | <http://localhost:12345> | shows the log pipeline components |

### Searching logs in Loki

On the dashboard, use the **Level** drop-down (info / warning / error) and the **Search** box above the *Application logs* panel. Or go to **Grafana → Explore → Loki** and try:

```logql
{service="todo-api"}                                   # all logs
{service="todo-api", level="error"}                    # filter by level
{service="todo-api"} |= "not found"                    # text search
{service="todo-api"} | json | status >= 500            # parse JSON and filter on a field
sum by (level) (count_over_time({service="todo-api"}[1m]))  # log volume per level
```

### Triggering the alerts

* **High error rate**: `docker compose up -d` with `FAILURE_RATE=0.3` in `.env`, then run the traffic script.
* **API down**: `docker compose stop todo-api` and wait about 1 minute.

### Stopping

```bash
docker compose down        # keep data volumes
docker compose down -v     # also delete Prometheus/Loki/Grafana data
```

## Run the app without Docker

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
pytest -v                          # run the tests
ruff check app tests scripts       # lint
```

## CI/CD pipeline (GitHub Actions)

`.github/workflows/ci-cd.yml` runs on every push and pull request to `main`, and can also be started by hand (*Actions → CI/CD → Run workflow*):

1. **Build**: install dependencies, lint with ruff, check that the app imports.
2. **Test**: run `pytest` and upload the JUnit report as an artifact.
3. **Package**: build the Docker image, start it and smoke-test `/health`, `/todos` and `/metrics`, then push it to `ghcr.io/hammadawk04/first-small-app:latest` and `:<commit-sha>` (not for pull requests).

No secrets are stored in the repo. The push uses the automatic `GITHUB_TOKEN`. To pull the published image:

```bash
docker pull ghcr.io/hammadawk04/first-small-app:latest
```

## Repository layout

```
app/                      FastAPI application (main.py, logging, metrics, store)
tests/                    pytest tests
scripts/generate_traffic.py
Dockerfile, .dockerignore
docker-compose.yml
.github/workflows/ci-cd.yml
observability/
  prometheus/prometheus.yml, alerts.yml
  grafana/provisioning/   data sources + dashboard provider
  grafana/dashboards/todo-api.json
  loki/loki-config.yml
  alloy/config.alloy
```

## Troubleshooting

* **No logs in Grafana**: check <http://localhost:12345>. Alloy needs the Docker socket (`/var/run/docker.sock`). On Docker Desktop for Windows/Mac this path works inside containers.
* **Port already in use**: change the left side of the `ports:` mapping in `docker-compose.yml`.
* **Slow requests from Windows to `localhost`**: use `http://127.0.0.1:8000` (Windows tries IPv6 first).
