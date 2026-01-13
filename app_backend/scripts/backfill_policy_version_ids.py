#!/usr/bin/env python
"""Backfill job_policy_versions junction table and normalize policy_uris in job specs.

This script:
1. Resolves policy URIs to UUIDs (both UUID-based and name-based)
2. Normalizes policy_uris in job specs to canonical UUID format
3. Populates the job_policy_versions junction table

Usage:
    STATS_DB_URI=postgresql://... python backfill_policy_version_ids.py [--dry-run] [--batch-size N]
"""

import argparse
import asyncio
import logging
from uuid import UUID

from sqlmodel import col, select

from metta.app_backend.database import db_session
from metta.app_backend.models.job_request import JobPolicyVersion, JobRequest
from metta.app_backend.models.policies import Policy, PolicyVersion
from metta.common.policy_uri import (
    POLICY_URI_PREFIX,
    extract_uuid_from_policy_uri,
    make_policy_uri,
    parse_policy_identifier,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def backfill(dry_run: bool = False, batch_size: int = 500) -> None:
    total_jobs_updated = 0
    total_links_created = 0
    batches_processed = 0

    # Cache for policy name -> policy_id lookups
    policy_cache: dict[str, UUID] = {}
    # Cache for (policy_id, version) -> policy_version_id lookups
    pv_cache: dict[tuple[UUID, int | None], UUID] = {}

    while True:
        async with db_session() as session:
            # Find jobs that don't have entries in the junction table yet
            # No offset needed - processed jobs are excluded by the subquery after commit
            subquery = select(JobPolicyVersion.job_id).distinct()
            query = (
                select(JobRequest)
                .where(col(JobRequest.id).notin_(subquery))
                .where(col(JobRequest.job)["policy_uris"].isnot(None))
                .order_by(col(JobRequest.id))
                .limit(batch_size)
            )
            result = await session.execute(query)
            jobs = list(result.scalars().all())

            if not jobs:
                break

            batch_jobs_updated = 0
            batch_links_created = 0

            for job in jobs:
                if job.job is None:
                    continue

                policy_uris = job.job.get("policy_uris")
                if not policy_uris or not isinstance(policy_uris, list):
                    continue

                resolved_ids: list[UUID] = []
                normalized_uris: list[str] = []
                needs_normalization = False

                for uri in policy_uris:
                    if not isinstance(uri, str):
                        continue

                    # Try UUID format first
                    pv_id = extract_uuid_from_policy_uri(uri)
                    if pv_id:
                        resolved_ids.append(pv_id)
                        normalized_uris.append(uri)  # Already normalized
                        continue

                    # Try name-based format
                    if not uri.startswith(POLICY_URI_PREFIX):
                        normalized_uris.append(uri)  # Keep as-is (e.g., file:// URIs)
                        continue

                    identifier = uri[len(POLICY_URI_PREFIX) :]
                    name, version = parse_policy_identifier(identifier)

                    # Look up policy
                    if name not in policy_cache:
                        policy_result = await session.execute(select(Policy).where(Policy.name == name))
                        policy = policy_result.scalar_one_or_none()
                        if policy:
                            policy_cache[name] = policy.id

                    if name not in policy_cache:
                        logger.debug(f"Policy not found: {name}")
                        normalized_uris.append(uri)  # Keep as-is
                        continue

                    policy_id = policy_cache[name]
                    cache_key = (policy_id, version)

                    # Look up policy version
                    if cache_key not in pv_cache:
                        if version is not None:
                            pv_result = await session.execute(
                                select(PolicyVersion).where(
                                    PolicyVersion.policy_id == policy_id, PolicyVersion.version == version
                                )
                            )
                        else:
                            pv_result = await session.execute(
                                select(PolicyVersion)
                                .where(PolicyVersion.policy_id == policy_id)
                                .order_by(col(PolicyVersion.version).desc())
                                .limit(1)
                            )
                        pv = pv_result.scalar_one_or_none()
                        if pv:
                            pv_cache[cache_key] = pv.id

                    if cache_key not in pv_cache:
                        logger.debug(f"Policy version not found: {name}:v{version}")
                        normalized_uris.append(uri)  # Keep as-is
                        continue

                    pv_id = pv_cache[cache_key]
                    resolved_ids.append(pv_id)
                    normalized_uris.append(make_policy_uri(pv_id))
                    needs_normalization = True

                if not dry_run:
                    # Update job spec if normalization occurred
                    if needs_normalization:
                        job.job = {**job.job, "policy_uris": normalized_uris}
                        batch_jobs_updated += 1

                    # Insert into junction table
                    for pv_id in resolved_ids:
                        session.add(JobPolicyVersion(job_id=job.id, policy_version_id=pv_id))
                        batch_links_created += 1
                else:
                    if needs_normalization:
                        batch_jobs_updated += 1
                    batch_links_created += len(resolved_ids)

            if not dry_run and (batch_jobs_updated > 0 or batch_links_created > 0):
                await session.commit()

            total_jobs_updated += batch_jobs_updated
            total_links_created += batch_links_created
            batches_processed += 1
            logger.info(
                f"Processed batch {batches_processed}: "
                f"{batch_jobs_updated} jobs normalized, {batch_links_created} links created"
            )

            if len(jobs) < batch_size:
                break

    action = "Would update" if dry_run else "Updated"
    logger.info(f"{action} {total_jobs_updated} job specs, created {total_links_created} junction table entries")


def main():
    parser = argparse.ArgumentParser(description="Backfill job_policy_versions and normalize policy_uris")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be done without making changes")
    parser.add_argument("--batch-size", type=int, default=500, help="Number of jobs to process per batch")
    args = parser.parse_args()

    asyncio.run(backfill(dry_run=args.dry_run, batch_size=args.batch_size))


if __name__ == "__main__":
    main()
