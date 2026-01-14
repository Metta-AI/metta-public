from typing import TYPE_CHECKING

import torch
from pydantic import Field

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import TrainingEnvironment
from mettagrid.base_config import Config

if TYPE_CHECKING:
    from metta.rl.trainer_config import TrainerConfig


class LossesConfig(Config):
    # Loss configs are stored in insertion order.
    losses: dict[str, LossConfig] = Field(default_factory=lambda: LossesConfig._default_losses())

    @classmethod
    def _default_losses(cls) -> dict[str, LossConfig]:
        # Insertion order defines execution order. You can override, remove, or add entries after init.
        return {
            "ppo_actor": PPOActorConfig(),
            "ppo_critic": PPOCriticConfig(),
        }

    def _configs(self) -> dict[str, LossConfig]:
        # Return losses in insertion order.
        return self.losses

    @property
    def loss_configs(self) -> dict[str, LossConfig]:
        return self._configs()

    def init_losses(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
    ) -> dict[str, Loss]:
        # Losses run in the order they are listed here.
        return {
            loss_name: loss_cfg.create(policy_assets, trainer_cfg, env, device, loss_name)
            for loss_name, loss_cfg in self._configs().items()
        }

    def __iter__(self):
        """Iterate over (name, config) pairs for all loss configs (in insertion order)."""
        for name, cfg in self.losses.items():
            yield name, cfg

    # Convenience dict-style access
    def __getitem__(self, key: str) -> LossConfig:
        return self.losses[key]

    def __setitem__(self, key: str, value: LossConfig) -> None:
        self.losses[key] = value

    def __delitem__(self, key: str) -> None:
        del self.losses[key]
