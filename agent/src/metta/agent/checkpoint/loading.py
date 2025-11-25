from __future__ import annotations

import shutil
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Iterator

import torch

from metta.agent.policy import PolicyArchitecture
from metta.common.s3_policy_spec_loader import policy_spec_from_s3_submission
from metta.common.util.file import local_copy, write_file
from metta.common.util.uri import ParsedURI
from metta.rl.policy_artifact import (
    PolicySpec,
    _normalize_policy_uri,
    save_policy_to_uri,
)
from metta.rl.policy_artifact import (
    policy_spec_from_uri as _base_policy_spec_from_uri,
)
from metta.rl.system_config import guess_data_dir
from mettagrid.policy.loader import initialize_or_load_policy
from mettagrid.policy.policy import MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _checkpoint_cache_dir() -> Path:
    cache_dir = guess_data_dir() / ".checkpoints"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def resolve_checkpoint_path(uri: str) -> Path:
    """Resolve a checkpoint URI (s3:// or local) to a durable local path."""
    normalized_uri = _normalize_policy_uri(uri)
    parsed = ParsedURI.parse(normalized_uri)

    if parsed.scheme == "mock":
        raise ValueError("mock:// checkpoints do not resolve to local files")

    if parsed.scheme == "file" and parsed.local_path is not None:
        if not parsed.local_path.exists():
            raise FileNotFoundError(f"Checkpoint file not found: {parsed.local_path}")
        return parsed.local_path

    if parsed.scheme == "s3":
        cache_dir = _checkpoint_cache_dir()
        filename = Path(parsed.path or parsed.key or "checkpoint.mpt").name
        local_path = cache_dir / filename
        with local_copy(parsed.canonical) as tmp_path:
            local_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tmp_path, local_path)
        return local_path

    raise ValueError(f"Unsupported checkpoint URI: {uri}")


def policy_spec_from_uri(
    uri: str,
    *,
    device: str | torch.device | None = None,
    strict: bool = True,
    display_name: str | None = None,
    policy_architecture: PolicyArchitecture | None = None,
    class_path: str | None = None,
) -> PolicySpec:
    """Build a PolicySpec for a checkpoint URI, resolving remote files locally."""
    spec = _base_policy_spec_from_uri(
        uri,
        device=device,
        strict=strict,
        display_name=display_name,
        policy_architecture=policy_architecture,
        class_path=class_path,
    )

    local_path: Path | None = None
    checkpoint_uri = spec.init_kwargs.get("checkpoint_uri", uri)
    parsed = ParsedURI.parse(checkpoint_uri)
    suffix = Path(parsed.path or "").suffix.lower()
    if parsed.scheme != "mock" and suffix in {".mpt", ".pt"}:
        try:
            local_path = resolve_checkpoint_path(checkpoint_uri)
        except FileNotFoundError:
            local_path = Path(spec.data_path).expanduser() if spec.data_path else None

    if local_path is not None:
        spec.data_path = str(local_path)
        spec.init_kwargs["checkpoint_path"] = str(local_path)

    return spec


@contextmanager
def policy_spec_from_any_uri(
    uri: str,
    *,
    device: str | torch.device | None = None,
    strict: bool = True,
    display_name: str | None = None,
    policy_architecture: PolicyArchitecture | None = None,
    class_path: str | None = None,
) -> Iterator[PolicySpec]:
    """Yield a PolicySpec for either an .mpt URI or a submission archive."""
    parsed = ParsedURI.parse(uri)
    suffix = Path(parsed.path or "").suffix.lower()

    if suffix == ".zip":
        with policy_spec_from_s3_submission(uri) as spec:
            if spec.data_path:
                spec.init_kwargs["checkpoint_path"] = spec.data_path
            yield spec
        return

    with nullcontext(
        policy_spec_from_uri(
            uri,
            device=device,
            strict=strict,
            display_name=display_name,
            policy_architecture=policy_architecture,
            class_path=class_path,
        )
    ) as spec:
        yield spec


def load_policy_from_uri(
    policy_env_info: PolicyEnvInterface,
    uri: str,
    *,
    device: str | torch.device | None = None,
    strict: bool = True,
    display_name: str | None = None,
    policy_architecture: PolicyArchitecture | None = None,
    class_path: str | None = None,
) -> MultiAgentPolicy:
    """Convenience wrapper to load a policy directly from a checkpoint URI."""
    with policy_spec_from_any_uri(
        uri,
        device=device,
        strict=strict,
        display_name=display_name,
        policy_architecture=policy_architecture,
        class_path=class_path,
    ) as spec:
        return initialize_or_load_policy(
            policy_env_info,
            spec,
            arch_hint=policy_architecture,
            device=device,
            strict=strict,
        )


def save_policy_checkpoint(
    destination: str | Path,
    policy: MultiAgentPolicy,
    *,
    arch_hint: PolicyArchitecture | None = None,
) -> str:
    """Persist a policy checkpoint to a local path or S3."""
    dest = str(destination)
    suffix = Path(dest).suffix.lower()
    parsed = ParsedURI.parse(dest)

    inner_policy = getattr(policy, "module", policy)
    architecture = arch_hint or getattr(inner_policy, "_policy_architecture", None)
    state_dict = inner_policy.state_dict()

    if suffix == ".mpt":
        if architecture is None:
            raise ValueError("policy_architecture is required when saving .mpt checkpoints")
        return save_policy_to_uri(dest, policy_architecture=architecture, state_dict=state_dict)

    if suffix == ".pt":
        cache_dir = _checkpoint_cache_dir()
        if parsed.scheme == "file" and parsed.local_path is not None:
            path = parsed.local_path
        else:
            path = cache_dir / Path(parsed.path or "checkpoint.pt").name

        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(state_dict, path)
        if parsed.scheme == "s3":
            write_file(dest, str(path))
            return dest
        return path.as_uri()

    raise ValueError(f"Unsupported checkpoint extension for save_policy_checkpoint: {dest}")
