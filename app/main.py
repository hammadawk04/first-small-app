"""Todo API.

Endpoints
---------
GET    /health            application status (used by Docker healthcheck and CI smoke test)
GET    /todos             list todos (optional ?done=true|false)
POST   /todos             create a todo
PATCH  /todos/{todo_id}   update title and/or mark done
DELETE /todos/{todo_id}   delete a todo
GET    /metrics           Prometheus metrics
"""

import asyncio
import logging
import random
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import __version__
from app.config import settings
from app.logging_config import setup_logging
from app.metrics import APP_INFO, IN_PROGRESS, LATENCY, REQUESTS
from app.store import TodoStore

setup_logging()
logger = logging.getLogger("todo_api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "todo-api started",
        extra={
            "version": __version__,
            "failure_rate": settings.failure_rate,
            "max_jitter_ms": settings.max_jitter_ms,
        },
    )
    yield
    logger.info("todo-api shutting down")


app = FastAPI(title="Todo API", version=__version__, lifespan=lifespan)
store = TodoStore()
START_TIME = time.time()

APP_INFO.info(
    {
        "version": __version__,
        "student_name": settings.student_name,
        "student_id": settings.student_id,
    }
)


class TodoCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TodoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    done: bool | None = None


class Todo(BaseModel):
    id: int
    title: str
    done: bool
    created_at: str


# --------------------------------------------------------------------------- #
# Middleware: one place that records metrics and writes a request log line.
# --------------------------------------------------------------------------- #
@app.middleware("http")
async def observe_requests(request: Request, call_next):
    start = time.perf_counter()
    IN_PROGRESS.inc()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        logger.exception(
            "Unhandled error while processing request",
            extra={"method": request.method, "path": request.url.path},
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
    finally:
        duration = time.perf_counter() - start
        IN_PROGRESS.dec()
        # Use the route template (/todos/{todo_id}) rather than the raw URL so
        # the number of metric series stays small.
        route = request.scope.get("route")
        path = route.path if route is not None else "unmatched"
        REQUESTS.labels(request.method, path, str(status_code)).inc()
        LATENCY.labels(request.method, path).observe(duration)

        if path not in ("/metrics", "/health"):
            level = (
                logging.ERROR
                if status_code >= 500
                else logging.WARNING if status_code >= 400 else logging.INFO
            )
            logger.log(
                level,
                "request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "route": path,
                    "status": status_code,
                    "duration_ms": round(duration * 1000, 2),
                    "client": request.client.host if request.client else None,
                },
            )


@app.exception_handler(RequestValidationError)
async def log_validation_error(request: Request, exc: RequestValidationError):
    logger.warning(
        "request validation failed",
        extra={"path": request.url.path, "errors": exc.errors()},
    )
    return await request_validation_exception_handler(request, exc)


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": settings.service_name,
        "version": __version__,
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "todos": store.count(),
        "student": f"{settings.student_name} ({settings.student_id})",
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/todos", response_model=list[Todo])
async def list_todos(done: bool | None = None) -> list[dict]:
    if settings.max_jitter_ms > 0:
        await asyncio.sleep(random.uniform(0, settings.max_jitter_ms) / 1000)
    items = store.list(done)
    logger.info("listed todos", extra={"count": len(items), "filter_done": done})
    return items


@app.post("/todos", response_model=Todo, status_code=status.HTTP_201_CREATED)
def create_todo(payload: TodoCreate) -> dict:
    if settings.failure_rate > 0 and random.random() < settings.failure_rate:
        # Simulated fault, so the demo has genuine 5xx errors and error logs.
        raise RuntimeError("simulated storage failure while saving todo")
    todo = store.add(payload.title.strip())
    logger.info("todo created", extra={"todo_id": todo["id"], "title": todo["title"]})
    return todo


@app.patch("/todos/{todo_id}", response_model=Todo)
def update_todo(todo_id: int, payload: TodoUpdate) -> dict:
    todo = store.update(todo_id, payload.title, payload.done)
    if todo is None:
        logger.warning("todo not found for update", extra={"todo_id": todo_id})
        raise HTTPException(status_code=404, detail=f"Todo {todo_id} not found")
    logger.info("todo updated", extra={"todo_id": todo_id, "done": todo["done"]})
    return todo


@app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_todo(todo_id: int) -> Response:
    if not store.delete(todo_id):
        logger.warning("todo not found for delete", extra={"todo_id": todo_id})
        raise HTTPException(status_code=404, detail=f"Todo {todo_id} not found")
    logger.info("todo deleted", extra={"todo_id": todo_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
