from __future__ import annotations

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

from mettagrid.policy.policy import PolicySpec
from mettagrid.policy.submission import POLICY_SPEC_FILENAME, SubmissionPolicySpec


@contextmanager
def policy_specs_as_uris(policy_specs: Sequence[PolicySpec]) -> Iterator[list[str]]:
    with tempfile.TemporaryDirectory() as temp_dir:
        base_dir = Path(temp_dir)
        policy_uris: list[str] = []
        for index, policy_spec in enumerate(policy_specs):
            policy_dir = base_dir / f"policy_{index}"
            policy_dir.mkdir(parents=True, exist_ok=False)
            data_path = None
            if policy_spec.data_path:
                data_path = str(Path(policy_spec.data_path).expanduser().resolve())
            submission_spec = SubmissionPolicySpec(
                class_path=policy_spec.class_path,
                data_path=data_path,
                init_kwargs=policy_spec.init_kwargs,
            )
            (policy_dir / POLICY_SPEC_FILENAME).write_text(submission_spec.model_dump_json())
            policy_uris.append(policy_dir.as_uri())
        yield policy_uris
