"""Optional helpers for working with metta policy artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _policy_artifact_module() -> Any:
    """Policy artifact helpers now live in metta; mettagrid no longer loads them."""
    raise ImportError(
        "Policy artifact handling is provided by metta.agent.checkpoint.*; "
        "mettagrid no longer bundles these helpers."
    )


def load_policy_artifact(path_or_uri: str | Path) -> Any:  # pragma: no cover - compatibility shim
    raise _policy_artifact_module()


def save_policy_artifact(path: str | Path, policy_architecture: Any, state_dict: dict[str, Any]) -> None:  # pragma: no cover - compatibility shim
    raise _policy_artifact_module()


def policy_spec_from_uri(uri: str, **kwargs: Any) -> Any:  # pragma: no cover - compatibility shim
    raise _policy_artifact_module()


def save_policy_to_uri(destination: str | Path, *, policy_architecture: Any, state_dict: dict[str, Any]) -> str:  # pragma: no cover - compatibility shim
    raise _policy_artifact_module()
