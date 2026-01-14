from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal, Mapping

import torch
from pydantic import Field, model_validator
from tensordict import TensorDict

from metta.rl.training.component import TrainerComponent
from metta.rl.training.scheduler import ScheduleRule
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)


class SamplingConfig(Config):
    """Configuration for minibatch sampling during training."""

    method: Literal["sequential", "prioritized"] = "sequential"
    prio_alpha: float = Field(default=0.0, ge=0, le=1.0)
    prio_beta0: float = Field(default=0.6, ge=0, le=1.0)


class TrajectoryIsolationSliceConfig(Config):
    """Declarative slice definition for trajectory isolation.

    Each slice corresponds to some fraction of the full environment workload and can
    be assigned one or more policies and zero or more losses.
    """

    name: str = Field(min_length=1)
    env_ratio: float = Field(gt=0.0, le=1.0)  # can be updated by the scheduler from epoch to epoch
    policies: list[str] = Field(min_length=1)
    losses: list[str] = Field(default_factory=list)
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)

    @model_validator(mode="after")
    def _validate_fields(self) -> "TrajectoryIsolationSliceConfig":
        # policy refs should be unique (within the slice)
        if len(set(self.policies)) != len(self.policies):
            raise ValueError(f"Duplicate policy reference(s) in slice '{self.name}': {self.policies}")

        # loss refs should be unique (within the slice)
        if len(set(self.losses)) != len(self.losses):
            raise ValueError(f"Duplicate loss reference(s) in slice '{self.name}': {self.losses}")

        return self


class TrajectoryIsolationConfig(Config):
    """Config for trajectory isolation slicing."""

    slices: list[TrajectoryIsolationSliceConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_fields(self) -> "TrajectoryIsolationConfig":
        slice_names = [s.name for s in self.slices]
        if len(set(slice_names)) != len(slice_names):
            raise ValueError(f"Duplicate slice name(s) in trajectory isolation config: {slice_names}")

        total_ratio = sum(float(s.env_ratio) for s in self.slices)
        if total_ratio > 1.0 + 1e-9:
            raise ValueError(f"Sum of slice env_ratio must be <= 1.0 (got {total_ratio})")

        # Loss names must be globally unique across slices.
        all_loss_names: list[str] = []
        for s in self.slices:
            all_loss_names.extend(s.losses)
        if len(set(all_loss_names)) != len(all_loss_names):
            raise ValueError(f"Duplicate loss name(s) across slices: {all_loss_names}")

        return self

    def validate_references(self, *, policy_assets: Mapping[str, Any], losses: Any) -> None:
        """Validate policy/loss references against available config objects.

        Args:
            policy_assets: mapping of policy-asset names (as used by TrainTool.policy_assets)
            losses: typically `TrainerConfig.losses` (LossesConfig)
        """

        available_policies = set(policy_assets.keys())
        available_losses = _available_loss_keys(losses)

        missing: list[str] = []
        for s in self.slices:
            missing_policies = [p for p in s.policies if p not in available_policies]
            if missing_policies:
                missing.append(
                    f"slice '{s.name}' references missing policy asset(s): {missing_policies} "
                    f"(available: {sorted(available_policies)})"
                )

            missing_losses = [loss for loss in s.losses if loss not in available_losses]
            if missing_losses:
                missing.append(
                    f"slice '{s.name}' references missing loss key(s): {missing_losses} "
                    f"(available: {sorted(available_losses)})"
                )

        if missing:
            raise ValueError("Invalid TrajectoryIsolationConfig references:\n- " + "\n- ".join(missing))


def _available_loss_keys(losses: Any) -> set[str]:
    """Return loss-config keys available on a LossesConfig-like object."""

    if losses is None:
        return set()

    # LossesConfig defines __iter__ yielding (name, cfg) for all loss configs.
    try:
        return {str(name) for name, _cfg in losses}
    except Exception:
        pass

    # Pydantic v2: model_fields on the class.
    fields = getattr(getattr(losses, "__class__", object), "model_fields", None)
    if isinstance(fields, dict):
        return {str(k) for k in fields.keys()}

    return set()


@dataclass(frozen=True)
class TrajectoryIsolationSliceRuntime:
    """runtime-derived slice information. the object is meant to live for an epoch.

    Depends on:
    - scheduled/annealed ratios (which change the config and can change epoch-to-epoch)
    - device / env batch sizing
    - self._rand_assignments
    """

    cfg: TrajectoryIsolationSliceConfig
    lower: float
    upper: float
    env_mask: torch.Tensor  # bool tensor aligned with env batch dimension

    @property
    def name(self) -> str:
        return self.cfg.name


class TrajectoryIsolator(TrainerComponent):
    """Runtime controller for trajectory isolation."""

    def __init__(
        self,
        config: TrajectoryIsolationConfig | None = None,
        *,
        rules: list[ScheduleRule] | None = None,
    ) -> None:
        super().__init__(epoch_interval=1, step_interval=0)
        self.config = config
        self.rules: list[ScheduleRule] = list(rules or [])

        # Keep random assignments stable across epochs to preserve env->slice continuity.
        # Initialized in `register()` once context/device/env are available.
        self._rand_assignments: torch.Tensor | None = None

        # Derived per-epoch runtime slices (do not mutate config objects).
        self._slice_plan: list[TrajectoryIsolationSliceRuntime] = []

        # Precomputed per-epoch values (updated in update_slice_ids).
        self._all_policies: set[str] = set()
        self._policy_to_slices: dict[str, list[TrajectoryIsolationSliceRuntime]] = {}

        # Latest per-slice TensorDict views created during rollout prep (ephemeral).
        self._latest_slice_tds: dict[str, TensorDict] = {}

    def register(self, context) -> None:  # type: ignore[override]
        super().register(context)
        # Attach to context so other components can discover it.
        context.trajectory_isolator = self

        # Initialize scheduled values for epoch 0 / first rollout.
        self.apply_rules()
        self._ensure_rand_assignments()
        self.update_slice_ids(context=self.context)

    def apply_rules(self) -> None:
        if not self.rules:
            return
        for rule in self.rules:
            rule.apply(obj=self.config, ctx=self.context)

    # ----------------- Trainer callbacks -----------------
    def on_rollout_end(self) -> None:
        # Allow step/metric-driven rules to update between rollout and train.
        self.apply_rules()

    def on_epoch_end(self, epoch: int) -> None:  # type: ignore[override]
        # Prepare values for next epoch's rollout.
        self.apply_rules()
        self.update_slice_ids(context=self.context)

    @property
    def slice_plan(self) -> list[TrajectoryIsolationSliceRuntime]:
        """Latest per-epoch slice runtime plan."""

        return self._slice_plan

    @property
    def latest_slice_tds(self) -> dict[str, TensorDict]:
        """Most recently prepared per-slice TensorDict views (ephemeral)."""

        return self._latest_slice_tds

    def _ensure_rand_assignments(self) -> None:
        # Only valid after register().
        # keep rand_assignments around: as we update every epoch, we want to try to keep the same trajectories
        # assigned to the same policy as much as possible to support state tracking for policy memory units.
        batch_size = int(self.context.env.batch_info.batch_size)
        device = self.context.device
        if self._rand_assignments is None:
            self._rand_assignments = torch.rand(batch_size, device=device)
            return
        if self._rand_assignments.numel() != batch_size:
            # Env sizing changed; reinitialize.
            self._rand_assignments = torch.rand(batch_size, device=device)
            logger.warning(
                "Rand assignments reinitialized at epoch %s due to batch sizing change",
                getattr(self.context, "epoch", None),
            )

    def update_slice_ids(self, context: Any) -> None:
        """Recompute the per-epoch slice plan from the current config.
        Schedulers may update env_ratio each epoch, so we recompute every epoch.
        """
        self._ensure_rand_assignments()

        # Validate that slice ratios sum to <= 1.0. We need to re-validate since a scheduler may update ratios.
        total_ratio = sum(slice.env_ratio for slice in self.config.slices)
        if total_ratio > 1.0 + 1e-9:
            # error message gives you epoch number anticipating bad scheduler config
            raise ValueError(f"Sum of slice env_ratio must be <= 1.0 (got {total_ratio}) at epoch {context.epoch}")

        plan: list[TrajectoryIsolationSliceRuntime] = []
        lower = 0.0
        for slice_cfg in self.config.slices:
            upper = lower + float(slice_cfg.env_ratio)
            env_mask = (self._rand_assignments >= lower) & (self._rand_assignments < upper)
            env_mask = env_mask.to(device=self.context.device)
            plan.append(
                TrajectoryIsolationSliceRuntime(
                    cfg=slice_cfg,
                    lower=float(lower),
                    upper=float(upper),
                    env_mask=env_mask,
                )
            )
            lower = upper

        self._slice_plan = plan

        # Precompute values that depend only on slice_plan (used multiple times per epoch).
        self._all_policies = {p for s in self._slice_plan for p in s.cfg.policies}
        self._policy_to_slices = {}
        for policy in self._all_policies:
            self._policy_to_slices[policy] = [
                s for s in self._slice_plan if policy in s.cfg.policies
            ]
        return

    # ----------------- Rollout Methods -----------------
    def prep_rollout_tds(self, world_td: TensorDict) -> None:
        """For each slice, create a nested key in the td with obs."""
        # These views are runtime-only and are overwritten each rollout.
        self._latest_slice_tds = {}

        # av need to figure out pre-allocation
        for runtime_slice in self._slice_plan:
            # for each slice, prep its td, keyed by the policy's(ies') name(s) in the slice
            if runtime_slice.env_mask.numel() == 0 or not bool(runtime_slice.env_mask.any()):
                # this slice no longer has any envs assigned to it
                continue
            slice_td = world_td[runtime_slice.env_mask]
            for policy in runtime_slice.cfg.policies:
                # Use nested-key set to avoid relying on implicit TensorDict construction.
                slice_td.set((policy, "env_obs"), slice_td["env"])
            self._latest_slice_tds[runtime_slice.name] = slice_td

            # for each loss in each slice, run the loss's preprocess_tds method
            for loss_key in runtime_slice.cfg.losses:
                loss = self.context.losses[loss_key]
                loss.rollout_preprocess(slice_td, self.context)  # losses should expect the format of the td here

        # for each policy, find the slices it is in, get the tds, and stitch tds together,
        # then forward the policy in one shot
        for policy in self._all_policies:
            slices_with_policy = [
                s for s in self._policy_to_slices[policy] if s.name in self._latest_slice_tds
            ]
            if not slices_with_policy:
                continue

            tds_with_policy = [self._latest_slice_tds[s.name] for s in slices_with_policy]
            stitched_td = torch.cat(tds_with_policy, dim=0)
            with torch.no_grad():
                self.context.policy_assets.get(policy).reset_memory()
                self.context.policy_assets.get(policy).forward(stitched_td)

            # Split the results back out to _latest_slice_tds
            split_sizes = [td.shape[0] for td in tds_with_policy]
            split_tds = stitched_td.split(split_sizes, dim=0)

            for s, updated_td in zip(slices_with_policy, split_tds, strict=True):
                self._latest_slice_tds[s.name] = updated_td

        for runtime_slice in self._slice_plan:
            # move the actions given by the first policy in the slice's policy list to the outer td. The environment
            # consumes actions read from the outer td. losses can override this behavior in their rollout postprocess
            # method.
            slice_td = self._latest_slice_tds[runtime_slice.name]
            first_policy_name = runtime_slice.cfg.policies[0]
            slice_td["actions"] = slice_td[first_policy_name]["actions"]

            # run all losses' rollout_postprocess methods
            for loss_key in runtime_slice.cfg.losses:
                loss = self.context.losses[loss_key]
                loss.rollout_postprocess(slice_td, self.context)  # losses should expect the format of the td here

        # write back to world_td
        for runtime_slice in self._slice_plan:
            if runtime_slice.name in self._latest_slice_tds:
                world_td[runtime_slice.env_mask] = self._latest_slice_tds[runtime_slice.name]

        return

    def training_process(self, Experience: Experience) -> None:
        # for each slice, run its sampling method on Experience.
        # take Experience, mask it, sample from the masked experience, return the minibatch and indices.

        # ensure the proportions are correct ie it takes the right percentage of the envs assigned to it.
        # for instance, if a policy has 50% of the envs assigned to it across multiple slices and there are two
        # minibatches per update epoch, then its minibatch (created by combining all samples from its slices) should
        # sample sum to 25% of the experience.
        # in the case where there is just one policy then the combination should replicate the total minibatch size in
        # core.py. This should be the case even if one slice is, say, 10% and another is 90%.



        # Get the first policy listed in the slice and forward that one, ignoring the others

        # for each policy, zero its optimizer,
        # stitch the minibatches together,
        # forward the policy, and
        # split the results back out to the slices.


    # ----------------- Evaluator/Simulation Methods -----------------
    def build_eval_plan(self, *args: Any, **kwargs: Any) -> None:
        """Hook called from the evaluator to plan per-slice evaluations.

        This will eventually return a plan describing per-slice policy specs and episode allocations.
        """

        _ = (args, kwargs)
        return None
