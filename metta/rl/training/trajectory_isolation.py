from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Mapping

import torch
from pydantic import Field, model_validator
from tensordict import NonTensorData, TensorDict

from metta.rl.advantage import compute_advantage, compute_delta_lambda
from metta.rl.training.batch import calculate_prioritized_sampling_params
from metta.rl.training.component import TrainerComponent
from metta.rl.training.scheduler import ScheduleRule
from metta.rl.utils import add_dummy_loss_for_unused_params, forward_policy_for_training
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from metta.rl.training import Experience


def _set_sequence_metadata(td: TensorDict, *, batch_size: int, time_steps: int = 1) -> None:
    total = batch_size * time_steps
    td.set("batch", torch.full((total,), batch_size, dtype=torch.long, device=td.device))
    td.set("bptt", torch.full((total,), time_steps, dtype=torch.long, device=td.device))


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
    primary_policy: str | None = None
    losses: list[str] = Field(default_factory=list)
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)

    @model_validator(mode="after")
    def _validate_fields(self) -> "TrajectoryIsolationSliceConfig":
        # policy refs should be unique (within the slice)
        if len(set(self.policies)) != len(self.policies):
            raise ValueError(f"Duplicate policy reference(s) in slice '{self.name}': {self.policies}")

        # ensure the primary policy is set and in the slice
        if self.primary_policy is None:
            self.primary_policy = self.policies[0]
        elif self.primary_policy not in self.policies:
            raise ValueError(
                f"Primary policy '{self.primary_policy}' is not listed in slice '{self.name}' policies: {self.policies}"
            )

        # loss refs should be unique (within the slice)
        if len(set(self.losses)) != len(self.losses):
            raise ValueError(f"Duplicate loss reference(s) in slice '{self.name}': {self.losses}")

        return self


class TrajectoryIsolationConfig(Config):
    """Config for trajectory isolation slicing."""

    slices: list[TrajectoryIsolationSliceConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_fields(self) -> "TrajectoryIsolationConfig":
        slice_names = [slice_config.name for slice_config in self.slices]
        if len(set(slice_names)) != len(slice_names):
            raise ValueError(f"Duplicate slice name(s) in trajectory isolation config: {slice_names}")

        total_ratio = sum(float(slice_config.env_ratio) for slice_config in self.slices)
        if total_ratio > 1.0 + 1e-9:
            raise ValueError(f"Sum of slice env_ratio must be <= 1.0 (got {total_ratio})")

        # Loss names must be globally unique across slices.
        all_loss_names: list[str] = []
        for slice_config in self.slices:
            all_loss_names.extend(slice_config.losses)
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
        for slice_config in self.slices:
            missing_policies = [
                policy_name for policy_name in slice_config.policies if policy_name not in available_policies
            ]
            if missing_policies:
                missing.append(
                    f"slice '{slice_config.name}' references missing policy asset(s): {missing_policies} "
                    f"(available: {sorted(available_policies)})"
                )

            missing_losses = [loss_name for loss_name in slice_config.losses if loss_name not in available_losses]
            if missing_losses:
                missing.append(
                    f"slice '{slice_config.name}' references missing loss key(s): {missing_losses} "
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
        return {str(field_name) for field_name in fields.keys()}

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

    def _split_rollout_td_per_slice(
        self,
        *,
        td: TensorDict,
        training_env_id: Any,
        context: Any,
    ) -> tuple[TensorDict | None, torch.Tensor | None]:
        """Prepare the per-slice TensorDict view and mask for a rollout step."""
        if self.env_mask.numel() == 0 or not bool(self.env_mask.any()):
            # This slice no longer has any envs assigned to it.
            return None, None

        env_indices = torch.arange(training_env_id.start, training_env_id.stop, device=td.device)
        slice_mask = self.env_mask[env_indices]
        if not bool(slice_mask.any()):
            return None, None

        base_td = td[slice_mask]
        _set_sequence_metadata(base_td, batch_size=base_td.batch_size.numel(), time_steps=1)
        slice_td = TensorDict({}, batch_size=base_td.batch_size, device=base_td.device)
        for policy_name in self.cfg.policies:
            slice_td.set(policy_name, base_td.clone())

        return slice_td, slice_mask

    def _run_loss_rollout_preprocesses(self, *, slice_td: TensorDict, context: Any) -> None:
        """Run loss preprocessors for the per-slice TensorDict."""
        for loss_key in self.cfg.losses:
            loss = context.losses[loss_key]
            loss.rollout_preprocess(slice_td, context)

    def _run_loss_rollout_postprocesses(self, *, slice_td: TensorDict, context: Any) -> None:
        """Run loss postprocessors for the per-slice TensorDict."""
        for loss_key in self.cfg.losses:
            loss = context.losses[loss_key]
            loss.rollout_postprocess(slice_td, context)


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
        self._slice_tds_rollout_step: dict[str, TensorDict] = {}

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

        return self._slice_tds_rollout_step

    def _ensure_rand_assignments(self) -> None:
        # Only valid after register().
        # keep rand_assignments around: as we update every epoch, we want to try to keep the same trajectories
        # assigned to the same policy as much as possible to support state tracking for policy memory units.
        batch_size = int(self.context.experience.total_agents)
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
        self._all_policies = {
            policy_name for runtime_slice in self._slice_plan for policy_name in runtime_slice.cfg.policies
        }
        self._policy_to_slices = {}
        for policy_name in self._all_policies:
            self._policy_to_slices[policy_name] = [
                runtime_slice for runtime_slice in self._slice_plan if policy_name in runtime_slice.cfg.policies
            ]
        return

    # ----------------- Rollout Methods -----------------
    def prep_rollout_tds(self, rollout_td: TensorDict) -> None:
        """For each slice, create policy-keyed tds for active envs."""
        # These views are runtime-only and are overwritten each rollout.
        self._slice_tds_rollout_step = {}
        self._slice_masks_rollout_step: dict[str, torch.Tensor] = {}

        # ==== for each slice, prep its td, keyed by the policy's(ies') name(s) in the slice ====
        for runtime_slice in self._slice_plan:
            # av need to figure out pre-allocation
            slice_td, slice_mask = runtime_slice._split_rollout_td_per_slice(
                td=rollout_td,
                training_env_id=self.context.training_env_id,
                context=self.context,
            )
            if slice_td is None or slice_mask is None:
                continue

            runtime_slice._run_loss_rollout_preprocesses(slice_td=slice_td, context=self.context)

            self._slice_tds_rollout_step[runtime_slice.name] = slice_td
            self._slice_masks_rollout_step[runtime_slice.name] = slice_mask

        # ==== for each policy, find the slices it is in, get the tds, and stitch tds together, then forward the policy
        # in one shot. This complication is becaues it's faster to parallelize a single forward pass. ===
        for policy_name in self._all_policies:
            slices_with_policy: list[TrajectoryIsolationSliceRuntime] = []
            tds_with_policy: list[TensorDict] = []
            for runtime_slice in self._policy_to_slices[policy_name]:
                if runtime_slice.name not in self._slice_tds_rollout_step:
                    continue
                slices_with_policy.append(runtime_slice)
                tds_with_policy.append(self._slice_tds_rollout_step[runtime_slice.name][policy_name])
            if not slices_with_policy:
                continue

            stitched_td = torch.cat(tds_with_policy, dim=0)
            _set_sequence_metadata(stitched_td, batch_size=stitched_td.batch_size.numel(), time_steps=1)
            with torch.no_grad():
                self.context.policy_assets.get(policy_name).reset_memory()
                self.context.policy_assets.get(policy_name).forward(stitched_td)

            # Split the results back out to _slice_tds_rollout_step
            split_sizes = [td.shape[0] for td in tds_with_policy]
            split_tds = stitched_td.split(split_sizes, dim=0)

            for runtime_slice, updated_td in zip(slices_with_policy, split_tds, strict=True):
                _set_sequence_metadata(updated_td, batch_size=updated_td.batch_size.numel(), time_steps=1)
                self._slice_tds_rollout_step[runtime_slice.name].set(policy_name, updated_td)

        # ==== take the policy output, split it back out to the slices, and run the losses' postprocess methods ====
        for runtime_slice in self._slice_plan:
            if runtime_slice.name not in self._slice_tds_rollout_step:
                continue
            # The environment consumes actions read from the outer td. losses can override this behavior in their
            # rollout postprocess method.
            rollout_slice_td = self._slice_tds_rollout_step[runtime_slice.name]

            # run all losses' rollout_postprocess methods
            runtime_slice._run_loss_rollout_postprocesses(slice_td=rollout_slice_td, context=self.context)

            # move the primary policy's td to the outer td. we pass only this back, discarding secondary policy outputs.
            primary_policy_output_td = rollout_slice_td[runtime_slice.cfg.primary_policy]
            self._slice_tds_rollout_step[runtime_slice.name] = primary_policy_output_td

        # ==== write back to td and give back to the core training loop ====
        for runtime_slice in self._slice_plan:
            if runtime_slice.name in self._slice_tds_rollout_step:
                mask = self._slice_masks_rollout_step[runtime_slice.name]
                rollout_td[mask] = self._slice_tds_rollout_step[runtime_slice.name]

        return

    def _slice_row_indices(
        self, experience: "Experience", runtime_slice: TrajectoryIsolationSliceRuntime
    ) -> torch.Tensor:
        env_ids = experience.buffer["training_env_ids"]
        env_ids = env_ids[:, 0, 0]
        env_ids = env_ids.to(dtype=torch.long, device=experience.device)

        slice_env_ids = torch.nonzero(runtime_slice.env_mask, as_tuple=False).flatten()
        if slice_env_ids.numel() == 0:
            return torch.empty((0,), device=experience.device, dtype=torch.long)
        if slice_env_ids.device != experience.device:
            slice_env_ids = slice_env_ids.to(device=experience.device)

        mask = torch.isin(env_ids, slice_env_ids)
        return torch.nonzero(mask, as_tuple=False).flatten().to(dtype=torch.long)

    def _allocate_slice_counts(
        self, slices: list[TrajectoryIsolationSliceRuntime], minibatch_segments: int
    ) -> dict[str, int]:
        raw_counts = {
            runtime_slice.name: float(minibatch_segments) * float(runtime_slice.cfg.env_ratio)
            for runtime_slice in slices
        }
        total_target = int(round(sum(raw_counts.values())))
        counts = {name: int(math.floor(raw)) for name, raw in raw_counts.items()}
        remainder = total_target - sum(counts.values())

        if remainder > 0:
            sorted_slices = sorted(raw_counts.items(), key=lambda item: item[1] - math.floor(item[1]), reverse=True)
            for name, _raw in sorted_slices[:remainder]:
                counts[name] += 1

        return counts

    def _sample_from_indices(
        self,
        *,
        experience: "Experience",
        indices: torch.Tensor,
        count: int,
        mb_idx: int,
        advantages: torch.Tensor,
        runtime_slice: TrajectoryIsolationSliceRuntime,
    ) -> TensorDict:
        bptt_horizon = experience.bptt_horizon
        device = experience.device

        if count <= 0 or indices.numel() == 0:
            empty_idx = torch.empty((0,), device=device, dtype=torch.long)
            shared_loss_mb_data = TensorDict({}, batch_size=(0, bptt_horizon), device=device)
            shared_loss_mb_data["sampled_mb"] = experience.buffer[empty_idx].clone()
            shared_loss_mb_data["indices"] = empty_idx[:, None].expand(-1, bptt_horizon)
            shared_loss_mb_data["advantages"] = torch.empty((0, bptt_horizon), device=device, dtype=advantages.dtype)
            shared_loss_mb_data["prio_weights"] = torch.empty((0, bptt_horizon), device=device, dtype=torch.float32)
            return shared_loss_mb_data

        indices = indices.to(device=device, dtype=torch.long)
        total = indices.numel()

        if runtime_slice.cfg.sampling.method == "prioritized":
            prio_alpha = runtime_slice.cfg.sampling.prio_alpha
            if prio_alpha <= 0.0:
                sampled_idx = self._sample_sequential_indices(indices, count, mb_idx)
                prio_weights = torch.ones((count, bptt_horizon), device=device, dtype=torch.float32)
            else:
                adv_subset = advantages[indices]
                adv_magnitude = adv_subset.abs().sum(dim=1)
                prio_vals = torch.nan_to_num(adv_magnitude**prio_alpha, 0, 0, 0)
                prio_probs = (prio_vals + 1e-6) / (prio_vals.sum() + 1e-6)
                beta = calculate_prioritized_sampling_params(
                    epoch=self.context.epoch,
                    total_timesteps=self.context.config.total_timesteps,
                    batch_size=self.context.config.batch_size,
                    prio_alpha=prio_alpha,
                    prio_beta0=runtime_slice.cfg.sampling.prio_beta0,
                )
                all_is_weights = (total * prio_probs) ** -beta
                replace = count > total
                picked = torch.multinomial(prio_probs, count, replacement=replace)
                sampled_idx = indices[picked]
                prio_weights = all_is_weights[picked].reshape(-1, 1).expand(-1, bptt_horizon)
        else:
            sampled_idx = self._sample_sequential_indices(indices, count, mb_idx)
            prio_weights = torch.ones((count, bptt_horizon), device=device, dtype=torch.float32)

        minibatch = experience.buffer[sampled_idx].clone()
        shared_loss_mb_data = TensorDict({}, batch_size=minibatch.batch_size, device=device)
        shared_loss_mb_data["prio_weights"] = prio_weights
        shared_loss_mb_data["sampled_mb"] = minibatch
        shared_loss_mb_data["indices"] = sampled_idx[:, None].expand(-1, bptt_horizon)
        shared_loss_mb_data["advantages"] = advantages[sampled_idx]
        return shared_loss_mb_data

    def _sample_sequential_indices(self, indices: torch.Tensor, count: int, mb_idx: int) -> torch.Tensor:
        if count <= 0 or indices.numel() == 0:
            return torch.empty((0,), device=indices.device, dtype=torch.long)

        order = torch.sort(indices).values
        total = order.numel()
        start = (mb_idx * count) % total
        offset = torch.arange(count, device=order.device, dtype=torch.long)
        pick = (start + offset) % total
        return order[pick]

    def training_process(
        self,
        experience: "Experience",
        update_epochs: int,
        max_grad_norm: float = 0.5,
    ) -> tuple[dict[str, float], int]:
        context = self.context
        device = experience.device

        experience.reset_importance_sampling_ratios()

        for loss in context.losses.values():
            loss.zero_loss_tracker()

        policy_specs = {
            name: policy_asset.get_agent_experience_spec()
            for name, policy_asset in context.policy_assets.policies.items()
        }
        policy_to_slices: dict[str, list[TrajectoryIsolationSliceRuntime]] = {}
        for runtime_slice in self._slice_plan:
            policy_to_slices.setdefault(runtime_slice.cfg.primary_policy, []).append(runtime_slice)

        policy_slice_counts = {
            policy: self._allocate_slice_counts(policy_to_slices[policy], experience.minibatch_segments)
            for policy in policy_to_slices
        }

        epochs_trained = 0
        for _ in range(update_epochs):
            stop_update_epoch = False

            if "values" in experience.buffer.keys():
                centered_rewards = experience.buffer["rewards"] - experience.buffer["reward_baseline"]
                advantages = compute_advantage(
                    experience.buffer["values"],
                    centered_rewards,
                    experience.buffer["dones"],
                    torch.ones_like(experience.buffer["values"]),
                    torch.zeros_like(experience.buffer["values"], device=device),
                    context.config.advantage.gamma,
                    context.config.advantage.gae_lambda,
                    device,
                    context.config.advantage.vtrace_rho_clip,
                    context.config.advantage.vtrace_c_clip,
                )
            else:
                advantages = torch.zeros(experience.buffer.batch_size, device=device, dtype=torch.float32)
            experience.buffer["advantages_full"] = advantages

            for mb_idx in range(experience.num_minibatches):
                if mb_idx % experience.accumulate_minibatches == 0:
                    for policy_name in policy_to_slices:
                        policy = context.policy_assets.get(policy_name)
                        optimizer = getattr(policy, "optimizer", None)
                        if optimizer is None:
                            continue
                        optimizer.zero_grad(set_to_none=True)

                for policy_name in policy_to_slices:
                    policy = context.policy_assets.get(policy_name)
                    policy_optimizer = getattr(policy, "optimizer", None)
                    if policy_optimizer is None:
                        continue

                    slices_with_policy = policy_to_slices.get(policy_name, [])
                    if not slices_with_policy:
                        continue

                    slice_mb_data: list[tuple[TrajectoryIsolationSliceRuntime, TensorDict]] = []
                    for runtime_slice in slices_with_policy:
                        count = policy_slice_counts[policy_name].get(runtime_slice.name, 0)
                        row_indices = self._slice_row_indices(experience, runtime_slice)
                        mb_data = self._sample_from_indices(
                            experience=experience,
                            indices=row_indices,
                            count=count,
                            mb_idx=mb_idx,
                            advantages=advantages,
                            runtime_slice=runtime_slice,
                        )
                        if mb_idx == 0:
                            mb_data["advantages_full"] = NonTensorData(advantages)
                        slice_mb_data.append((runtime_slice, mb_data))

                    tds_for_policy = [mb["sampled_mb"] for _slice, mb in slice_mb_data]
                    total_segments = sum(int(td.batch_size[0]) for td in tds_for_policy)
                    if total_segments == 0:
                        continue

                    stitched_td = torch.cat(tds_for_policy, dim=0)
                    policy_td = forward_policy_for_training(policy, stitched_td, policy_specs[policy_name])

                    split_sizes = [int(td.batch_size[0]) for td in tds_for_policy]
                    split_policy_tds = policy_td.split(split_sizes, dim=0)

                    used_keys: set[str] = set()
                    total_loss = torch.tensor(0.0, dtype=torch.float32, device=device)
                    stop_update_epoch_mb = False

                    for (runtime_slice, mb_data), policy_split_td in zip(slice_mb_data, split_policy_tds, strict=True):
                        mb_data["policy_td"] = policy_split_td
                        sampled_mb = mb_data["sampled_mb"]

                        use_delta_lambda = False
                        for loss_key in runtime_slice.cfg.losses:
                            loss_obj = context.losses[loss_key]
                            critic_update = getattr(getattr(loss_obj, "cfg", None), "critic_update", None)
                            if critic_update == "gtd_lambda" and loss_obj._loss_gate_allows("train", context):
                                use_delta_lambda = True
                                break

                        if use_delta_lambda:
                            if "values" not in sampled_mb.keys():
                                raise RuntimeError("delta_lambda advantages require minibatch['values']")
                            new_values = policy_split_td["values"]
                            if new_values.dim() == 3 and new_values.shape[-1] == 1:
                                new_values = new_values.squeeze(-1)
                            new_values = new_values.reshape(sampled_mb["values"].shape)

                            centered_rewards = sampled_mb["rewards"] - sampled_mb["reward_baseline"]
                            mb_data["advantages_pg"] = compute_delta_lambda(
                                values=new_values,
                                rewards=centered_rewards,
                                dones=sampled_mb["dones"],
                                gamma=float(context.config.advantage.gamma),
                                gae_lambda=float(context.config.advantage.gae_lambda),
                            )
                        else:
                            values_for_adv = sampled_mb["values"] if "values" in sampled_mb.keys() else None
                            if values_for_adv is not None:
                                if values_for_adv.dim() > 2:
                                    values_for_adv = values_for_adv.mean(dim=-1)
                                importance_sampling_ratio = mb_data.get("importance_sampling_ratio", None)
                                if importance_sampling_ratio is None:
                                    importance_sampling_ratio = torch.ones_like(values_for_adv)
                                with torch.no_grad():
                                    centered_rewards = sampled_mb["rewards"] - sampled_mb["reward_baseline"]
                                    mb_data["advantages_pg"] = compute_advantage(
                                        values_for_adv,
                                        centered_rewards,
                                        sampled_mb["dones"],
                                        importance_sampling_ratio,
                                        mb_data["advantages"].clone(),
                                        context.config.advantage.gamma,
                                        context.config.advantage.gae_lambda,
                                        device,
                                        context.config.advantage.vtrace_rho_clip,
                                        context.config.advantage.vtrace_c_clip,
                                    )
                            else:
                                mb_data["advantages_pg"] = mb_data["advantages"]

                        for loss_key in runtime_slice.cfg.losses:
                            loss_obj = context.losses[loss_key]
                            if loss_obj._loss_gate_allows("train", context):
                                used_keys.update(loss_obj.policy_output_keys(policy_split_td))
                            loss_val, mb_data, loss_requests_stop = loss_obj.train(mb_data, context, mb_idx)
                            total_loss = total_loss + loss_val
                            stop_update_epoch_mb = stop_update_epoch_mb or loss_requests_stop

                    if stop_update_epoch_mb:
                        stop_update_epoch = True
                        break

                    total_loss = add_dummy_loss_for_unused_params(total_loss, td=policy_td, used_keys=used_keys)
                    total_loss.backward()

                    if (mb_idx + 1) % experience.accumulate_minibatches == 0:
                        actual_max_grad_norm = max_grad_norm
                        for loss_obj in context.losses.values():
                            if hasattr(loss_obj.cfg, "max_grad_norm"):
                                actual_max_grad_norm = loss_obj.cfg.max_grad_norm
                                break

                        torch.nn.utils.clip_grad_norm_(policy.parameters(), actual_max_grad_norm)
                        policy_optimizer.step()

                        if device.type == "cuda":
                            torch.cuda.synchronize()

                if stop_update_epoch:
                    break

                for loss_obj in context.losses.values():
                    loss_obj.on_mb_end(context, mb_idx)

            epochs_trained += 1
            if stop_update_epoch:
                break

        for loss_obj in context.losses.values():
            loss_obj.on_train_phase_end(context)

        losses_stats: dict[str, float] = {}
        for _loss_name, loss_obj in context.losses.items():
            losses_stats.update(loss_obj.stats())

        return losses_stats, epochs_trained

    # ----------------- Evaluator/Simulation Methods -----------------
    def build_eval_plan(self, *args: Any, **kwargs: Any) -> None:
        """Hook called from the evaluator to plan per-slice evaluations.

        This will eventually return a plan describing per-slice policy specs and episode allocations.
        """

        _ = (args, kwargs)
        return None
