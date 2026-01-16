"""Gradient statistics computation callback."""

import logging

import torch
from pydantic import Field

from metta.rl.training import TrainerComponent
from mettagrid.base_config import Config

logger = logging.getLogger(__name__)


class GradientReporterConfig(Config):
    """Configuration for gradient statistics computation."""

    epoch_interval: int = Field(default=0, ge=0)
    """How often to compute gradient statistics (in epochs)."""


class GradientReporter(TrainerComponent):
    """Computes gradient statistics for monitoring."""

    def __init__(self, config: GradientReporterConfig):
        """Initialize gradient reporter component."""
        enabled = config.epoch_interval > 0
        super().__init__(epoch_interval=config.epoch_interval if enabled else 0)
        self._master_only = True
        self._enabled = enabled

    def on_epoch_end(self, epoch: int) -> None:
        """Compute gradient statistics for all trainable policies and stash on trainer."""
        if not self._enabled:
            return

        context = self.context
        policy_assets = context.policy_assets

        grad_stats = {}
        for policy_name, policy in policy_assets.policies.items():
            # Only process trainable policies
            if not policy_assets.get_config(policy_name).trainable:
                continue

            # Collect gradients for this policy
            gradients = [param.grad.view(-1) for param in policy.parameters() if param.grad is not None]
            if not gradients:
                continue

            # Compute statistics for this policy
            grad_tensor = torch.cat(gradients).to(torch.float32)
            grad_stats[f"grad/{policy_name}/mean"] = grad_tensor.mean().item()
            grad_stats[f"grad/{policy_name}/variance"] = grad_tensor.var().item()
            grad_stats[f"grad/{policy_name}/norm"] = grad_tensor.norm(2).item()

        if not grad_stats:
            return

        self.context.update_gradient_stats(grad_stats)

        stats_reporter = context.stats_reporter
        if stats_reporter and hasattr(stats_reporter, "update_grad_stats"):
            stats_reporter.update_grad_stats(grad_stats)
