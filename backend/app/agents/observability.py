"""Agent execution observability helper recording AgentExecution and ToolExecution metrics."""

from contextlib import contextmanager
import time
from typing import Any, Generator

from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm import Session

from app.database.models import AgentExecution


@contextmanager
def track_agent_execution(
    db: Session,
    *,
    conversation_id: str | None,
    agent_name: str,
    task: str,
    input_summary: str,
    retry_count: int = 0,
) -> Generator[AgentExecution, None, None]:
    """Create and finalize an AgentExecution row with accurate wall-clock timing."""
    exec_row = AgentExecution(
        conversation_id=conversation_id if conversation_id and conversation_id != "eval" else None,
        agent_name=agent_name,
        task=task,
        status="running",
        execution_time=0.0,
        retry_count=retry_count,
        token_usage=0,
        input_summary=input_summary[:500],
    )
    try:
        db.add(exec_row)
        db.flush()
    except InvalidRequestError:
        # Session is in a flush cycle (e.g. inside LangGraph parallel node) — skip DB record
        pass

    started = time.perf_counter()
    try:
        yield exec_row
        exec_row.execution_time = round(time.perf_counter() - started, 4)
        if exec_row.status == "running":
            exec_row.status = "completed"
    except Exception as exc:
        exec_row.execution_time = round(time.perf_counter() - started, 4)
        exec_row.status = "failed"
        exec_row.error = str(exc)
        raise
    finally:
        try:
            db.flush()
        except InvalidRequestError:
            pass


def make_timeline_event(agent: str, task: str, status: str, details: str = "") -> dict[str, Any]:
    return {
        "agent": agent,
        "task": task,
        "status": status,
        "details": details,
    }

