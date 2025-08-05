"""Checkpoint management for Metta training."""

import logging
import os
from pathlib import Path
from typing import Any

import torch
from omegaconf import DictConfig

from metta.agent.metta_agent import DistributedMettaAgent, MettaAgent, PolicyAgent, make_policy
from metta.agent.policy_record import PolicyRecord
from metta.agent.policy_store import PolicyStore
from metta.common.profiling.stopwatch import Stopwatch
from metta.common.util.collections import remove_none_values
from metta.common.util.fs import wait_for_file
from metta.common.util.heartbeat import record_heartbeat
from metta.eval.eval_request_config import EvalRewardSummary
from metta.mettagrid.mettagrid_env import MettaGridEnv
from metta.rl.env_config import EnvConfig
from metta.rl.kickstarter import Kickstarter
from metta.rl.policy_management import cleanup_old_policies, validate_policy_environment_match
from metta.rl.puffer_policy import PytorchAgent
from metta.rl.trainer_checkpoint import TrainerCheckpoint
from metta.rl.trainer_config import CheckpointConfig, TrainerConfig
from metta.rl.utils import should_run

logger = logging.getLogger(__name__)


class CheckpointManager:
    """Manages checkpointing for both trainer state and policies."""

    def __init__(
        self,
        policy_store: PolicyStore,
        checkpoint_config: CheckpointConfig,
        device: torch.device,
        is_master: bool,
        rank: int,
        run_name: str,
    ):
        """Initialize checkpoint manager.

        Args:
            checkpoint_dir: Directory to save checkpoints
            policy_store: PolicyStore instance for saving/loading policies
            trainer_cfg: Trainer configuration
            device: Training device
            is_master: Whether this is the master process
            rank: Process rank for distributed training
            run_name: Name of the current run
        """
        self.policy_store = policy_store
        self.checkpoint_cfg = checkpoint_config
        self.device = device
        self.is_master = is_master
        self.rank = rank
        self.run_name = run_name

        # Ensure checkpoint directory exists
        Path(self.checkpoint_cfg.checkpoint_dir).mkdir(parents=True, exist_ok=True)

    def save_checkpoint(
        self,
        agent_step: int,
        epoch: int,
        optimizer: torch.optim.Optimizer,
        policy_path: str,
        timer: Stopwatch,
        run_dir: str,
        kickstarter: Kickstarter | None = None,
        force: bool = False,
    ) -> bool:
        """Save trainer checkpoint if needed.

        Args:
            agent_step: Current agent step
            epoch: Current epoch
            optimizer: Optimizer to save state from
            policy_path: Path to the saved policy
            timer: Stopwatch timer instance
            run_dir: Directory to save checkpoint in
            kickstarter: Optional kickstarter object for teacher_uri
            force: Force save even if interval not reached

        Returns:
            True if checkpoint was saved, False otherwise
        """
        should_save = should_run(epoch, self.checkpoint_cfg.checkpoint_interval, self.is_master, force)
        if not should_save:
            return False

        logger.info(f"Saving checkpoint at epoch {epoch}")

        # Record heartbeat to prevent timeout during long save operations
        record_heartbeat()

        # Create checkpoint
        checkpoint = TrainerCheckpoint(
            agent_step=agent_step,
            epoch=epoch,
            optimizer_state_dict=optimizer.state_dict(),
            policy_path=policy_path,
            stopwatch_state=timer.save_state(),
            extra_args=remove_none_values({"teacher_pr_uri": kickstarter and kickstarter.teacher_uri}),
        )

        # Save checkpoint
        checkpoint.save(run_dir)

        # Cleanup old policies
        cleanup_old_policies(self.checkpoint_cfg.checkpoint_dir)

        return True

    def save_policy(
        self,
        policy: PolicyAgent,
        epoch: int,
        agent_step: int,
        evals: EvalRewardSummary,
        timer: Stopwatch,
        initial_policy_record: PolicyRecord | None,
        force: bool = False,
    ) -> Any | None:
        """Save policy with metadata if needed.

        Args:
            policy: Policy to save
            epoch: Current epoch
            agent_step: Current agent step
            evals: Evaluation scores
            timer: Stopwatch timer
            initial_policy_record: Initial policy record for metadata
            force: Force save even if interval not reached

        Returns:
            Saved policy record or None
        """
        # Allow non-master ranks through; they are handled below
        if not should_run(
            epoch, self.checkpoint_cfg.checkpoint_interval, is_master=True, force=force, non_master_ok=True
        ):
            return None

        # Now all ranks that should save are here
        # Only master saves policies, but all ranks must participate in barrier
        if not self.is_master:
            # Non-master ranks need to participate in the barrier below
            if torch.distributed.is_initialized():
                torch.distributed.barrier()
            return None

        logger.info(f"Saving policy at epoch {epoch}")

        # Record heartbeat to prevent timeout during long save operations
        record_heartbeat()

        # Extract the actual policy module from distributed wrapper if needed
        policy_to_save: MettaAgent | PytorchAgent = (
            policy.module if isinstance(policy, DistributedMettaAgent) else policy
        )

        # Build metadata
        name = self.policy_store.make_model_name(epoch)

        # Extract average reward and scores from evals
        evals_dict = {
            "category_scores": evals.category_scores.copy(),
            "simulation_scores": {f"{cat}/{sim}": score for (cat, sim), score in evals.simulation_scores.items()},
            "avg_category_score": evals.avg_category_score,
            "avg_simulation_score": evals.avg_simulation_score,
        }

        # TODO: reformat this; there is redundancy
        metadata = {
            "epoch": epoch,
            "agent_step": agent_step,
            "total_time": timer.get_elapsed(),
            "total_train_time": timer.get_all_elapsed().get("_rollout", 0) + timer.get_all_elapsed().get("_train", 0),
            "run": self.run_name,
            "initial_pr": initial_policy_record.uri if initial_policy_record else None,
            "evals": evals_dict,
            "avg_reward": evals.avg_category_score,
            "score": evals.avg_simulation_score,  # Aggregated score for sweep evaluation
        }

        # Save original feature mapping
        if isinstance(policy_to_save, MettaAgent):
            original_feature_mapping = policy_to_save.get_original_feature_mapping()
            if original_feature_mapping is not None:
                metadata["original_feature_mapping"] = original_feature_mapping
                logger.info(
                    f"Saving original_feature_mapping with {len(original_feature_mapping)} features to metadata"
                )

        # Create and save policy record
        policy_record = self.policy_store.create_empty_policy_record(
            name=name, checkpoint_dir=self.checkpoint_cfg.checkpoint_dir
        )
        policy_record.metadata = metadata
        policy_record.policy = policy_to_save

        saved_policy_record = self.policy_store.save(policy_record)
        logger.info(f"Successfully saved policy at epoch {epoch}")

        # Clean up old policies periodically
        if should_run(epoch, 10, self.is_master):
            cleanup_old_policies(self.checkpoint_cfg.checkpoint_dir)

        # Synchronize all ranks to ensure the policy is fully saved before continuing
        if torch.distributed.is_initialized():
            torch.distributed.barrier()

        return saved_policy_record

    def load_or_create_policy(
        self,
        agent_cfg: DictConfig,
        env_cfg: EnvConfig,
        trainer_cfg: TrainerConfig,
        checkpoint: TrainerCheckpoint | None,
        metta_grid_env: MettaGridEnv,
    ) -> PolicyRecord:
        """
        Load or initialize policy with distributed coordination.

        First, checks if there is an existing policy at any of:
            - checkpoint.policy_path
            - trainer_cfg.initial_policy.uri
            - default_path (checkpoint_dir/model_{epoch}.pt)
        If so, returns the policy record.

        If not, then distributed workers wait until the master creates the policy at default_path,
        and the master creates a new policy record and saves it to default_path.
        """

        # Check if policy already exists at default path - all ranks check this
        default_model_name = self.policy_store.make_model_name(0)
        default_path = os.path.join(trainer_cfg.checkpoint.checkpoint_dir, default_model_name)

        # First priority: checkpoint
        policy_record: PolicyRecord | None = None
        policy_path: str | None = (
            (checkpoint and checkpoint.policy_path)
            or (trainer_cfg.initial_policy and trainer_cfg.initial_policy.uri)
            or (default_path if os.path.exists(default_path) else None)
        )
        if policy_path:
            logger.info(f"Loading policy from {policy_path}")
            policy_record = self.policy_store.policy_record(policy_path)
        elif self.is_master:
            logger.info("No existing policy found, creating new one")
            new_policy_record = self.policy_store.create_empty_policy_record(
                checkpoint_dir=trainer_cfg.checkpoint.checkpoint_dir, name=default_model_name
            )
            new_policy_record.policy = make_policy(metta_grid_env, env_cfg, agent_cfg)
            policy_record = self.policy_store.save(new_policy_record)
            logger.info(f"Created and saved new policy to {policy_record.uri}")

            # Synchronize with non-master ranks after saving
            if torch.distributed.is_initialized():
                torch.distributed.barrier()

        elif torch.distributed.is_initialized():
            logger.info(
                f"No existing policy found. Rank {self.rank}: Waiting for master to create policy at {default_path}"
            )
            torch.distributed.barrier()

            def log_progress(elapsed: float, status: str) -> None:
                if status == "waiting" and int(elapsed) % 10 == 0 and elapsed > 0:
                    logger.info(f"Rank {self.rank}: Still waiting for policy file... ({elapsed:.0f}s elapsed)")
                elif status == "found":
                    logger.info(f"Rank {self.rank}: Policy file found, waiting for write to complete...")
                elif status == "stable":
                    logger.info(f"Rank {self.rank}: Policy file stable after {elapsed:.1f}s")

            if not wait_for_file(default_path, timeout=300, progress_callback=log_progress):
                raise RuntimeError(f"Rank {self.rank}: Timeout waiting for policy at {default_path}")

            try:
                policy_record = self.policy_store.policy_record(default_path)
            except Exception as e:
                raise RuntimeError(f"Rank {self.rank}: Failed to load policy from {default_path}: {e}") from e
        else:
            raise RuntimeError(f"Non-master rank {self.rank} found without torch.distributed initialized")

        validate_policy_environment_match(policy_record.policy, metta_grid_env)
        return policy_record
