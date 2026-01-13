import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from metta.app_backend.auth import CheckUser
from metta.app_backend.database import db_session
from metta.app_backend.job_runner.dispatcher import dispatch_job
from metta.app_backend.models.job_request import (
    JobPolicyVersion,
    JobRequest,
    JobRequestCreate,
    JobRequestUpdate,
    JobStatus,
    JobType,
)
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.app_backend.route_logger import timed_http_handler
from metta.common.policy_uri import (
    POLICY_URI_PREFIX,
    extract_uuid_from_policy_uri,
    make_policy_uri,
    parse_policy_identifier,
)

logger = logging.getLogger(__name__)

VALID_TRANSITIONS = {
    JobStatus.pending: {JobStatus.dispatched},
    JobStatus.dispatched: {
        JobStatus.running,
        JobStatus.failed,
        JobStatus.completed,  # allowed for watcher reconciliation
    },
    JobStatus.running: {JobStatus.completed, JobStatus.failed},
}


async def _resolve_policy_uri(uri: str, session: AsyncSession) -> UUID | None:
    """Resolve a policy URI to a policy version UUID.

    Supports:
    - metta://policy/<uuid> - returns the UUID directly
    - metta://policy/<name> - returns the latest version's UUID
    - metta://policy/<name>:latest - returns the latest version's UUID
    - metta://policy/<name>:v<N> - returns the specific version's UUID
    """
    if not uri.startswith(POLICY_URI_PREFIX):
        return None

    # Try UUID format first
    uuid_from_uri = extract_uuid_from_policy_uri(uri)
    if uuid_from_uri:
        return uuid_from_uri

    # Parse name-based format
    identifier = uri[len(POLICY_URI_PREFIX) :]
    if not identifier:
        return None

    name, version = parse_policy_identifier(identifier)

    # Query for the policy by name
    policy_result = await session.execute(select(Policy).where(Policy.name == name))
    policy = policy_result.scalar_one_or_none()
    if not policy:
        logger.warning(f"Policy not found for URI: {uri}")
        return None

    # Query for the policy version
    if version is not None:
        pv_result = await session.execute(
            select(PolicyVersion).where(PolicyVersion.policy_id == policy.id, PolicyVersion.version == version)
        )
    else:
        # Get the latest version
        pv_result = await session.execute(
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == policy.id)
            .order_by(col(PolicyVersion.version).desc())
            .limit(1)
        )

    pv = pv_result.scalar_one_or_none()
    if not pv:
        logger.warning(f"Policy version not found for URI: {uri}")
        return None

    return pv.id


async def _resolve_and_normalize_policy_uris(
    job_spec: dict[str, Any], session: AsyncSession
) -> tuple[list[UUID], dict[str, Any]]:
    """Resolve policy URIs to UUIDs and normalize the job spec.

    Returns:
        Tuple of (resolved policy version IDs, normalized job spec with canonical URIs)
    """
    policy_uris = job_spec.get("policy_uris")
    if not policy_uris or not isinstance(policy_uris, list):
        return [], job_spec

    resolved_ids: list[UUID] = []
    normalized_uris: list[str] = []

    for uri in policy_uris:
        if not isinstance(uri, str):
            continue

        resolved_id = await _resolve_policy_uri(uri, session)
        if resolved_id:
            resolved_ids.append(resolved_id)
            normalized_uris.append(make_policy_uri(resolved_id))
        else:
            # Keep unresolved URIs as-is (e.g., file:// URIs)
            normalized_uris.append(uri)

    # Create normalized job spec
    normalized_spec = {**job_spec, "policy_uris": normalized_uris}
    return resolved_ids, normalized_spec


def create_job_router() -> APIRouter:
    router = APIRouter(prefix="/jobs", tags=["jobs"])

    @router.post("/batch")
    @timed_http_handler
    async def create_jobs_batch(jobs: list[JobRequestCreate], user: CheckUser) -> list[UUID]:
        if not jobs:
            return []

        # Create all jobs in db as pending, resolving and normalizing policy URIs
        db_jobs: list[JobRequest] = []
        async with db_session() as session:
            for job_create in jobs:
                job_data = job_create.model_dump()
                original_spec = job_data.get("job", {})

                # Resolve and normalize policy URIs
                policy_version_ids, normalized_spec = await _resolve_and_normalize_policy_uris(original_spec, session)
                job_data["job"] = normalized_spec

                db_job = JobRequest(
                    **job_data,
                    user_id=user.id,
                    status=JobStatus.pending,
                )
                session.add(db_job)
                await session.flush()  # Get the job ID

                # Insert into junction table
                for pv_id in policy_version_ids:
                    session.add(JobPolicyVersion(job_id=db_job.id, policy_version_id=pv_id))

                db_jobs.append(db_job)
            await session.commit()
            # Capture IDs before session closes
            jobs_for_dispatch = [(j.id, j) for j in db_jobs]

        class _DispatchResult(BaseModel):
            k8s_job_name: str | None = None
            error: str | None = None
            time: datetime

        # Dispatch each job (outside DB session)
        dispatch_results: dict[UUID, _DispatchResult] = {}
        for job_id, db_job in jobs_for_dispatch:
            try:
                dispatch_results[job_id] = _DispatchResult(k8s_job_name=dispatch_job(db_job), time=datetime.now(UTC))
            except Exception as e:
                logger.error(f"Failed to dispatch job {job_id}: {e}", exc_info=True)
                dispatch_results[job_id] = _DispatchResult(error=str(e), time=datetime.now(UTC))

        # Update DB with dispatch results
        async with db_session() as session:
            query = await session.execute(select(JobRequest).where(col(JobRequest.id).in_(dispatch_results.keys())))
            job_requests = list(query.scalars().all())
            for job_request in job_requests:
                result = dispatch_results.get(job_request.id)
                if not result:
                    logger.error(f"Job {job_request.id} not found in dispatch results")
                    continue
                if result.k8s_job_name:
                    job_request.status = JobStatus.dispatched
                    job_request.worker = result.k8s_job_name
                    job_request.dispatched_at = result.time
                else:
                    job_request.status = JobStatus.failed
                    job_request.error = result.error
            await session.commit()
            return [job_request.id for job_request in job_requests]

    @router.get("")
    @timed_http_handler
    async def list_jobs(
        _user: CheckUser,
        job_type: JobType | None = Query(default=None),
        statuses: list[JobStatus] | None = Query(default=None),
        job_id: UUID | None = Query(default=None),
        policy_version_id: UUID | None = Query(default=None),
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> list[JobRequest]:
        async with db_session() as session:
            query = select(JobRequest).order_by(col(JobRequest.created_at).desc()).offset(offset).limit(limit)
            if job_id:
                query = query.where(JobRequest.id == job_id)
            if statuses:
                query = query.where(col(JobRequest.status).in_(statuses))
            if job_type:
                query = query.where(col(JobRequest.job_type) == job_type)
            if policy_version_id:
                query = query.join(JobPolicyVersion, JobPolicyVersion.job_id == JobRequest.id).where(
                    JobPolicyVersion.policy_version_id == policy_version_id
                )
            result = await session.execute(query)
            return list(result.scalars().all())

    @router.get("/{job_id}")
    @timed_http_handler
    async def get_job(job_id: UUID, _user: CheckUser) -> JobRequest:
        async with db_session() as session:
            result = await session.execute(select(JobRequest).where(JobRequest.id == job_id))
            row = result.scalar_one_or_none()
            if not row:
                raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
            return row

    @router.post("/{job_id}")
    @timed_http_handler
    async def update_job(job_id: UUID, request: JobRequestUpdate, _user: CheckUser) -> JobRequest:
        async with db_session() as session:
            result = await session.execute(select(JobRequest).where(JobRequest.id == job_id))
            job = result.scalar_one_or_none()
            if not job:
                raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

            if request.status is not None:
                allowed = VALID_TRANSITIONS.get(job.status, set())
                if request.status not in allowed:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Cannot transition from {job.status} to {request.status}",
                    )

                job.status = request.status

                if request.status == JobStatus.running:
                    job.running_at = datetime.now(UTC)
                    if request.worker:
                        job.worker = request.worker

            if request.error is not None:
                job.error = request.error

            if request.result is not None:
                job.result = request.result
                job.completed_at = datetime.now(UTC)

            await session.commit()
            await session.refresh(job)
            return job

    return router
