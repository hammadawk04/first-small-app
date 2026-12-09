"""A thread-safe in-memory todo store (deliberately simple - no database)."""

import threading
from datetime import UTC, datetime

from app.metrics import TODO_ITEMS


class TodoStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[int, dict] = {}
        self._next_id = 1

    def _update_gauges(self) -> None:
        done = sum(1 for t in self._items.values() if t["done"])
        TODO_ITEMS.labels(state="done").set(done)
        TODO_ITEMS.labels(state="open").set(len(self._items) - done)

    def list(self, done: bool | None = None) -> list[dict]:
        with self._lock:
            items = list(self._items.values())
        if done is not None:
            items = [t for t in items if t["done"] == done]
        return items

    def get(self, todo_id: int) -> dict | None:
        with self._lock:
            return self._items.get(todo_id)

    def add(self, title: str) -> dict:
        with self._lock:
            todo = {
                "id": self._next_id,
                "title": title,
                "done": False,
                "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            self._items[todo["id"]] = todo
            self._next_id += 1
            self._update_gauges()
            return todo

    def update(self, todo_id: int, title: str | None, done: bool | None) -> dict | None:
        with self._lock:
            todo = self._items.get(todo_id)
            if todo is None:
                return None
            if title is not None:
                todo["title"] = title
            if done is not None:
                todo["done"] = done
            self._update_gauges()
            return todo

    def delete(self, todo_id: int) -> bool:
        with self._lock:
            removed = self._items.pop(todo_id, None) is not None
            self._update_gauges()
            return removed

    def count(self) -> int:
        with self._lock:
            return len(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._next_id = 1
            self._update_gauges()
