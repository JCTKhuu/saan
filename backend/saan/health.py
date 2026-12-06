import asyncio
import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

DB_TIMEOUT_S = 2.0
HEARTBEAT_FRESH_S = 60.0
STUCK_TODO_S = 60.0

_HEARTBEAT_SQL = text(
    "SELECT extract(epoch FROM now() - max(last_heartbeat)) FROM procrastinate_workers"
)
_STUCK_SQL = text(
    """
    SELECT extract(epoch FROM now() - min(GREATEST(e.at, COALESCE(j.scheduled_at, e.at))))
    FROM procrastinate_jobs j
    JOIN procrastinate_events e ON e.job_id = j.id AND e.type = 'deferred'
    WHERE j.status = 'todo' AND j.task_name = 'parse_document'
      AND (j.scheduled_at IS NULL OR j.scheduled_at <= now())
    """
)


def worker_status(
    *, db_ok: bool, heartbeat_age: float | None, oldest_todo_age: float | None
) -> tuple[bool | None, str]:
    """Pure worker verdict from the freshest heartbeat and oldest waiting parse job (seconds)."""
    if not db_ok:
        return None, "unknown"
    if heartbeat_age is not None and heartbeat_age <= HEARTBEAT_FRESH_S:
        return True, "Worker running"
    if oldest_todo_age is not None and oldest_todo_age > STUCK_TODO_S:
        return False, "Jobs are waiting but no worker is processing them"
    if heartbeat_age is not None:
        return False, "No recent worker heartbeat"
    return None, "No worker activity seen yet"


async def _probe(factory: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    async with factory() as session:
        await session.execute(text("SELECT 1"))
        heartbeat: float | None = None
        todo: float | None = None
        try:
            heartbeat = (await session.execute(_HEARTBEAT_SQL)).scalar()
            todo = (await session.execute(_STUCK_SQL)).scalar()
        except Exception:
            logger.warning("worker health query failed", exc_info=True)
            return {"db_ok": True, "queue_ok": False}
    return {
        "db_ok": True,
        "queue_ok": True,
        "heartbeat_age": None if heartbeat is None else float(heartbeat),
        "oldest_todo_age": None if todo is None else float(todo),
    }


async def check_health(factory: async_sessionmaker[AsyncSession], version: str) -> dict[str, Any]:
    probe: dict[str, Any] = {"db_ok": False}
    db_detail = "Database unavailable"
    try:
        probe = await asyncio.wait_for(_probe(factory), DB_TIMEOUT_S)
        db_detail = "Connected"
    except Exception as exc:
        logger.warning("health: database check failed: %s", type(exc).__name__)
    if probe["db_ok"] and not probe.get("queue_ok", True):
        worker: tuple[bool | None, str] = (None, "unknown (job tables not readable; migrate?)")
    else:
        worker = worker_status(
            db_ok=probe["db_ok"],
            heartbeat_age=probe.get("heartbeat_age"),
            oldest_todo_age=probe.get("oldest_todo_age"),
        )
    db_ok = bool(probe["db_ok"])
    return {
        "status": "ok" if db_ok and worker[0] is not False else "degraded",
        "version": version,
        "checks": {
            "database": {"ok": db_ok, "detail": db_detail},
            "worker": {"ok": worker[0], "detail": worker[1]},
        },
    }
