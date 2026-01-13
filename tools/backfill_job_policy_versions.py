#!/usr/bin/env python3
import asyncio
import logging
from uuid import UUID

from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.metta_scheme_resolver import MettaSchemeResolver
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 100


def resolve_policy_version_ids(policy_uris: list[str]) -> list[UUID]:
    resolver = MettaSchemeResolver()
    policy_version_ids: list[UUID] = []

    for uri in policy_uris:
        if not uri.startswith("metta://"):
            continue
        try:
            pv = resolver.get_policy_version(uri)
            policy_version_ids.append(pv.id)
        except Exception as e:
            logger.warning(f"Failed to resolve policy URI {uri}: {e}")

    return policy_version_ids


async def backfill():
    total_processed = 0
    total_associations = 0
    offset = 0

    while True:
        async with db_session() as session:
            subquery = select(JobPolicyVersion.job_id).where(JobPolicyVersion.job_id == JobRequest.id)
            query = (
                select(JobRequest)
                .where(~subquery.exists())
                .order_by(col(JobRequest.created_at).desc())
                .offset(offset)
                .limit(BATCH_SIZE)
            )
            result = await session.execute(query)
            jobs = list(result.scalars().all())

            if not jobs:
                break

            jobs_with_associations = 0
            for job in jobs:
                policy_uris = job.job.get("policy_uris", []) if job.job else []
                pv_ids = resolve_policy_version_ids(policy_uris)
                if pv_ids:
                    jobs_with_associations += 1
                    for pv_id in pv_ids:
                        session.add(JobPolicyVersion(job_id=job.id, policy_version_id=pv_id))
                        total_associations += 1

            await session.commit()
            total_processed += len(jobs)
            offset += len(jobs) - jobs_with_associations
            logger.info(f"Processed {total_processed} jobs, created {total_associations} associations")

    logger.info(f"Backfill complete. Processed {total_processed} jobs, created {total_associations} associations")


if __name__ == "__main__":
    asyncio.run(backfill())
