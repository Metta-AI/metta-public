# pyright: reportArgumentType=false

from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import text

from metta.app_backend.database import get_db, with_db
from metta.app_backend.models.eval_task import EvalTask, FinishedTaskStatus, TaskAttempt, TaskStatus


class EvalTaskRow(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    command: str
    data_uri: str | None
    git_hash: str | None
    attributes: dict[str, Any]
    user_id: str
    created_at: datetime
    is_finished: bool
    latest_attempt_id: int | None
    attempt_number: int | None = 0
    status: TaskStatus = "unprocessed"
    status_details: dict[str, Any] | None = None
    assigned_at: datetime | None = None
    assignee: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    output_log_path: str | None = None

    @classmethod
    def from_task_and_attempt(cls, task: EvalTask, attempt: TaskAttempt | None) -> "EvalTaskRow":
        return cls(
            id=task.id,  # type: ignore[arg-type]
            command=task.command,
            data_uri=task.data_uri,
            git_hash=task.git_hash,
            attributes=task.attributes or {},
            user_id=task.user_id,
            created_at=task.created_at,
            is_finished=task.is_finished,
            latest_attempt_id=task.latest_attempt_id,
            attempt_number=attempt.attempt_number if attempt else 0,
            status=attempt.status if attempt else "unprocessed",  # type: ignore[arg-type]
            status_details=attempt.status_details if attempt else None,
            assigned_at=attempt.assigned_at if attempt else None,
            assignee=attempt.assignee if attempt else None,
            started_at=attempt.started_at if attempt else None,
            finished_at=attempt.finished_at if attempt else None,
            output_log_path=attempt.output_log_path if attempt else None,
        )


class TaskAttemptRow(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    task_id: int
    attempt_number: int
    assigned_at: datetime | None
    assignee: str | None
    started_at: datetime | None
    finished_at: datetime | None
    output_log_path: str | None
    status: TaskStatus
    status_details: dict[str, Any] | None

    @classmethod
    def from_model(cls, attempt: TaskAttempt) -> "TaskAttemptRow":
        return cls(
            id=attempt.id,  # type: ignore[arg-type]
            task_id=attempt.task_id,
            attempt_number=attempt.attempt_number,
            assigned_at=attempt.assigned_at,
            assignee=attempt.assignee,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
            output_log_path=attempt.output_log_path,
            status=attempt.status,  # type: ignore[arg-type]
            status_details=attempt.status_details,
        )


class TaskStatusUpdate(BaseModel):
    status: TaskStatus
    clear_assignee: bool = False
    status_details: dict[str, Any] = Field(default_factory=dict)


@with_db
async def create_eval_task(
    command: str,
    user_id: str,
    attributes: dict[str, Any],
    git_hash: str | None = None,
    data_uri: str | None = None,
) -> EvalTaskRow:
    session = get_db()

    task = EvalTask(
        command=command,
        data_uri=data_uri,
        git_hash=git_hash,
        attributes=attributes,
        user_id=user_id,
    )
    session.add(task)
    await session.flush()

    attempt = TaskAttempt(task_id=task.id, attempt_number=0, status="unprocessed")  # type: ignore[arg-type]
    session.add(attempt)
    await session.flush()

    task.latest_attempt_id = attempt.id
    await session.flush()

    return EvalTaskRow.from_task_and_attempt(task, attempt)


@with_db
async def get_available_tasks(limit: int = 200) -> list[EvalTaskRow]:
    session = get_db()
    query = text("""
        SELECT * FROM eval_tasks_view
        WHERE status = 'unprocessed' AND assignee IS NULL AND is_finished = FALSE
        ORDER BY created_at ASC
        LIMIT :limit
    """)
    result = await session.execute(query, {"limit": limit})
    rows = result.mappings().all()
    return [EvalTaskRow(**dict(row)) for row in rows]


@with_db
async def claim_tasks(task_ids: list[int], assignee: str) -> list[int]:
    if not task_ids:
        return []

    session = get_db()
    query = text("""
        UPDATE task_attempts
        SET assignee = :assignee, assigned_at = NOW()
        WHERE id IN (
            SELECT latest_attempt_id FROM eval_tasks
            WHERE id = ANY(:task_ids) AND is_finished = FALSE
        )
        AND status = 'unprocessed'
        AND assignee IS NULL
        RETURNING task_id
    """)
    result = await session.execute(query, {"assignee": assignee, "task_ids": task_ids})
    rows = result.fetchall()
    return [row[0] for row in rows]


@with_db
async def get_claimed_tasks(assignee: str | None = None) -> list[EvalTaskRow]:
    session = get_db()
    if assignee is not None:
        query = text("""
            SELECT * FROM eval_tasks_view
            WHERE assignee = :assignee AND is_finished = FALSE
            ORDER BY created_at ASC
        """)
        result = await session.execute(query, {"assignee": assignee})
    else:
        query = text("""
            SELECT * FROM eval_tasks_view
            WHERE assignee IS NOT NULL AND is_finished = FALSE
            ORDER BY created_at ASC
        """)
        result = await session.execute(query)
    rows = result.mappings().all()
    return [EvalTaskRow(**dict(row)) for row in rows]


@with_db
async def start_task(task_id: int) -> None:
    session = get_db()
    query = text("""
        UPDATE task_attempts
        SET status = 'running', started_at = NOW()
        WHERE id = (SELECT latest_attempt_id FROM eval_tasks WHERE id = :task_id)
    """)
    await session.execute(query, {"task_id": task_id})


@with_db
async def finish_task(
    task_id: int, status: FinishedTaskStatus, status_details: dict[str, Any], log_path: str | None = None
) -> None:
    session = get_db()

    update_attempt = text("""
        UPDATE task_attempts
        SET status = :status, finished_at = NOW(), status_details = :status_details, output_log_path = :log_path
        WHERE id = (SELECT latest_attempt_id FROM eval_tasks WHERE id = :task_id)
    """)
    await session.execute(
        update_attempt,
        {"status": status, "status_details": status_details, "log_path": log_path, "task_id": task_id},
    )

    get_attempt = text("""
        SELECT attempt_number FROM task_attempts
        WHERE id = (SELECT latest_attempt_id FROM eval_tasks WHERE id = :task_id)
    """)
    result = await session.execute(get_attempt, {"task_id": task_id})
    row = result.fetchone()
    if row is None:
        raise RuntimeError(f"Failed to get attempt number for task {task_id}")
    current_attempt = row[0]

    should_finish = status != "system_error" or current_attempt >= 2

    if should_finish:
        finish_task_query = text("UPDATE eval_tasks SET is_finished = TRUE WHERE id = :task_id")
        await session.execute(finish_task_query, {"task_id": task_id})
    else:
        create_attempt = text("""
            INSERT INTO task_attempts (task_id, attempt_number, status)
            VALUES (:task_id, :attempt_number, 'unprocessed')
        """)
        await session.execute(create_attempt, {"task_id": task_id, "attempt_number": current_attempt + 1})

        update_latest = text("""
            UPDATE eval_tasks
            SET latest_attempt_id = (
                SELECT id FROM task_attempts WHERE task_id = :task_id ORDER BY attempt_number DESC LIMIT 1
            )
            WHERE id = :task_id
        """)
        await session.execute(update_latest, {"task_id": task_id})


@with_db
async def get_latest_assigned_task_for_worker(assignee: str) -> EvalTaskRow | None:
    session = get_db()
    query = text("""
        SELECT * FROM eval_tasks_view
        WHERE assignee = :assignee AND assigned_at IS NOT NULL
        ORDER BY assigned_at DESC
        LIMIT 1
    """)
    result = await session.execute(query, {"assignee": assignee})
    row = result.mappings().first()
    return EvalTaskRow(**dict(row)) if row else None


@with_db
async def get_task_by_id(task_id: int) -> EvalTaskRow | None:
    session = get_db()
    query = text("SELECT * FROM eval_tasks_view WHERE id = :task_id")
    result = await session.execute(query, {"task_id": task_id})
    row = result.mappings().first()
    return EvalTaskRow(**dict(row)) if row else None


@with_db
async def get_task_attempts(task_id: int) -> list[TaskAttemptRow]:
    session = get_db()
    query = text("""
        SELECT * FROM task_attempts
        WHERE task_id = :task_id
        ORDER BY attempt_number ASC
    """)
    result = await session.execute(query, {"task_id": task_id})
    rows = result.mappings().all()
    return [TaskAttemptRow(**dict(row)) for row in rows]


@with_db
async def get_all_tasks(
    limit: int = 500,
    statuses: list[TaskStatus] | None = None,
    git_hash: str | None = None,
) -> list[EvalTaskRow]:
    session = get_db()

    where_parts = []
    params: dict[str, Any] = {"limit": limit}

    if statuses:
        where_parts.append("status = ANY(:statuses)")
        params["statuses"] = statuses

    if git_hash:
        where_parts.append("git_hash = :git_hash")
        params["git_hash"] = git_hash

    where_clause = " AND ".join(where_parts) if where_parts else "1=1"

    query = text(f"""
        SELECT * FROM eval_tasks_view
        WHERE {where_clause}
        ORDER BY created_at DESC
        LIMIT :limit
    """)
    result = await session.execute(query, params)
    rows = result.mappings().all()
    return [EvalTaskRow(**dict(row)) for row in rows]


@with_db
async def get_tasks_paginated(
    page: int = 1,
    page_size: int = 50,
    status: str | None = None,
    assignee: str | None = None,
    user_id: str | None = None,
    command: str | None = None,
    created_at: str | None = None,
    assigned_at: str | None = None,
) -> tuple[list[EvalTaskRow], int]:
    session = get_db()

    where_parts = []
    params: dict[str, Any] = {}

    if status:
        where_parts.append("status = :status")
        params["status"] = status

    if assignee:
        where_parts.append("assignee ILIKE :assignee")
        params["assignee"] = f"%{assignee}%"

    if user_id:
        where_parts.append("user_id ILIKE :user_id")
        params["user_id"] = f"%{user_id}%"

    if command:
        where_parts.append("command ILIKE :command")
        params["command"] = f"%{command}%"

    if created_at:
        where_parts.append("CAST(created_at AS TEXT) ILIKE :created_at")
        params["created_at"] = f"%{created_at}%"

    if assigned_at:
        where_parts.append("CAST(assigned_at AS TEXT) ILIKE :assigned_at")
        params["assigned_at"] = f"%{assigned_at}%"

    where_clause = " AND ".join(where_parts) if where_parts else "1=1"

    count_query = text(f"SELECT COUNT(*) FROM eval_tasks_view WHERE {where_clause}")
    count_result = await session.execute(count_query, params)
    total_count: int = count_result.scalar_one()

    offset = (page - 1) * page_size
    params["limit"] = page_size
    params["offset"] = offset

    query = text(f"""
        SELECT * FROM eval_tasks_view
        WHERE {where_clause}
        ORDER BY created_at DESC
        LIMIT :limit OFFSET :offset
    """)
    result = await session.execute(query, params)
    rows = result.mappings().all()

    return [EvalTaskRow(**dict(row)) for row in rows], total_count


@with_db
async def get_git_hashes_for_workers(assignees: list[str]) -> dict[str, list[str]]:
    if not assignees:
        return {}

    session = get_db()
    query = text("""
        SELECT DISTINCT assignee, git_hash
        FROM eval_tasks_view
        WHERE assignee = ANY(:assignees)
    """)
    result = await session.execute(query, {"assignees": assignees})
    rows = result.fetchall()

    res: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        if row[1]:
            res[row[0]].append(row[1])
    return dict(res)
