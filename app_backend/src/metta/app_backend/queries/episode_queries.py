# pyright: reportArgumentType=false
# SQLModel's Relationship() returns the target type, not SQLAlchemy's InstrumentedAttribute,
# causing false positives on join() and selectinload() calls.

import json
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlmodel import col, select

from metta.app_backend.database import get_db, with_db
from metta.app_backend.models.episodes import Episode, EpisodePolicy, EpisodePolicyMetric, EpisodeTag
from metta.app_backend.models.policies import PolicyVersion


class EpisodeWithTags(BaseModel):
    id: UUID
    primary_pv_id: UUID | None
    replay_url: str | None
    thumbnail_url: str | None
    attributes: dict[str, Any] = Field(default_factory=dict)
    eval_task_id: UUID | None
    created_at: Any
    tags: dict[str, str] = Field(default_factory=dict)
    avg_rewards: dict[UUID, float] = Field(default_factory=dict)

    @field_validator("attributes", mode="before")
    @classmethod
    def _ensure_dict_attributes(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            parsed = json.loads(value)
            if not isinstance(parsed, dict):
                raise ValueError("attributes must be a JSON object")
            return parsed
        raise ValueError("attributes must be a dictionary")


@with_db
async def record_episode(
    id: UUID,
    data_uri: str,
    primary_pv_id: UUID | None,
    replay_url: str | None,
    attributes: dict[str, Any],
    eval_task_id: UUID | None,
    thumbnail_url: str | None,
    tags: list[tuple[str, str]],
    policy_versions: list[tuple[UUID, int]],
    policy_metrics: list[tuple[UUID, str, float]],
) -> UUID:
    session = get_db()

    episode = Episode(
        id=id,
        data_uri=data_uri,
        primary_pv_id=primary_pv_id,
        replay_url=replay_url,
        thumbnail_url=thumbnail_url,
        attributes=attributes,
        eval_task_id=eval_task_id,
    )
    session.add(episode)
    await session.flush()

    for pv_id, num_agents in policy_versions:
        ep = EpisodePolicy(episode_id=id, policy_version_id=pv_id, num_agents=num_agents)
        session.add(ep)

    for key, value in tags:
        tag = EpisodeTag(episode_id=id, key=key, value=value)
        session.add(tag)

    await session.flush()

    if policy_metrics:
        pv_uuids = list({pv_id for pv_id, _, _ in policy_metrics})
        stmt = select(PolicyVersion.id, PolicyVersion.internal_id).where(col(PolicyVersion.id).in_(pv_uuids))
        pv_rows = (await session.execute(stmt)).all()
        pv_uuid_to_internal: dict[UUID, int] = {row[0]: row[1] for row in pv_rows if row[1] is not None}

        for pv_id, metric_name, metric_value in policy_metrics:
            if pv_id in pv_uuid_to_internal:
                metric = EpisodePolicyMetric(
                    episode_internal_id=episode.internal_id,
                    pv_internal_id=pv_uuid_to_internal[pv_id],
                    metric_name=metric_name,
                    value=metric_value,
                )
                session.add(metric)

    await session.flush()
    return id


@with_db
async def get_episodes(
    *,
    primary_policy_version_ids: list[UUID] | None = None,
    episode_ids: list[UUID] | None = None,
    tag_filters: dict[str, list[str] | None] | None = None,
    limit: int | None = 200,
    offset: int = 0,
) -> list[EpisodeWithTags]:
    session = get_db()

    where_conditions: list[str] = []
    params: dict[str, Any] = {}

    if primary_policy_version_ids:
        where_conditions.append("e.primary_pv_id = ANY(:primary_pv_ids)")
        params["primary_pv_ids"] = primary_policy_version_ids

    if episode_ids:
        where_conditions.append("e.id = ANY(:episode_ids)")
        params["episode_ids"] = episode_ids

    if tag_filters:
        for idx, (tag_key, tag_values) in enumerate(tag_filters.items()):
            if tag_values:
                where_conditions.append(f"""EXISTS (
                    SELECT 1 FROM episode_tags et_{idx}
                    WHERE et_{idx}.episode_id = e.id
                      AND et_{idx}.key = :tag_key_{idx}
                      AND et_{idx}.value = ANY(:tag_values_{idx})
                )""")
                params[f"tag_key_{idx}"] = tag_key
                params[f"tag_values_{idx}"] = tag_values
            else:
                where_conditions.append(f"""EXISTS (
                    SELECT 1 FROM episode_tags et_{idx}
                    WHERE et_{idx}.episode_id = e.id
                      AND et_{idx}.key = :tag_key_{idx}
                )""")
                params[f"tag_key_{idx}"] = tag_key

    where_clause = f"WHERE {' AND '.join(where_conditions)}" if where_conditions else ""

    limit_clause = ""
    if limit is not None:
        limit_clause = "LIMIT :limit"
        params["limit"] = limit
    if offset > 0:
        limit_clause += " OFFSET :offset" if limit_clause else "OFFSET :offset"
        params["offset"] = offset

    query = text(f"""
WITH episode_tags_agg AS (
    SELECT episode_id, jsonb_object_agg(key, value) AS tags
    FROM episode_tags
    GROUP BY episode_id
),
episode_avg_rewards AS (
    SELECT
        e_sub.id AS episode_id,
        jsonb_object_agg(
            pv.id::text,
            epm.value / NULLIF(ep.num_agents, 0)
        ) FILTER (
            WHERE epm.metric_name = 'reward'
              AND ep.num_agents IS NOT NULL
              AND ep.num_agents > 0
        ) AS avg_rewards
    FROM episodes e_sub
    JOIN episode_policies ep ON ep.episode_id = e_sub.id
    JOIN policy_versions pv ON pv.id = ep.policy_version_id
    JOIN episode_policy_metrics epm
        ON epm.episode_internal_id = e_sub.internal_id
       AND epm.pv_internal_id = pv.internal_id
    GROUP BY e_sub.id
)
SELECT
    e.id,
    e.primary_pv_id,
    e.replay_url,
    e.thumbnail_url,
    COALESCE(e.attributes, '{{}}'::jsonb) AS attributes,
    e.eval_task_id,
    e.created_at,
    COALESCE(t.tags, '{{}}'::jsonb) AS tags,
    COALESCE(r.avg_rewards, '{{}}'::jsonb) AS avg_rewards
FROM episodes e
LEFT JOIN episode_tags_agg t ON t.episode_id = e.id
LEFT JOIN episode_avg_rewards r ON r.episode_id = e.id
{where_clause}
ORDER BY e.created_at DESC
{limit_clause}
""")

    result = await session.execute(query, params)
    rows = result.fetchall()

    episodes = []
    for row in rows:
        avg_rewards = row[8] or {}
        episodes.append(
            EpisodeWithTags(
                id=row[0],
                primary_pv_id=row[1],
                replay_url=row[2],
                thumbnail_url=row[3],
                attributes=row[4],
                eval_task_id=row[5],
                created_at=row[6],
                tags=row[7] or {},
                avg_rewards={UUID(str(k)): v for k, v in avg_rewards.items()},
            )
        )

    return episodes
