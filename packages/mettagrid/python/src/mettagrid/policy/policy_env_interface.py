"""Policy environment interface for providing environment information to policies."""

import json

import gymnasium as gym
from pydantic import BaseModel

from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.mettagrid_c import dtype_observations


class PolicyEnvInterface(BaseModel):
    """Interface providing environment information needed by policies.

    This class encapsulates the environment configuration details that policies
    need to initialize their networks, such as observation dimensions, action spaces,
    and agent counts.
    """

    obs_features: list[ObservationFeatureSpec]
    tags: list[str]
    action_names: list[str]
    num_agents: int
    observation_shape: tuple[int, ...]
    obs_width: int
    obs_height: int
    assembler_protocols: list  # Assembler protocols for recipe initialization

    @property
    def observation_space(self) -> gym.spaces.Box:
        """Observation space derived from observation_shape."""
        return gym.spaces.Box(0, 255, self.observation_shape, dtype=dtype_observations)

    @property
    def action_space(self) -> gym.spaces.Discrete:
        """Action space derived from action_names."""
        return gym.spaces.Discrete(len(self.action_names))

    @property
    def tag_id_to_name(self) -> dict[int, str]:
        """Tag ID to name mapping, derived from alphabetically-sorted tags list."""
        return {i: name for i, name in enumerate(self.tags)}

    @staticmethod
    def from_mg_cfg(mg_cfg: MettaGridConfig) -> "PolicyEnvInterface":
        """Create PolicyEnvInterface from MettaGridConfig.

        Args:
            mg_cfg: The MettaGrid configuration

        Returns:
            A PolicyEnvInterface instance with environment information
        """
        # Extract assembler protocols if available
        assembler_protocols = []
        assembler_config = mg_cfg.game.objects.get("assembler")
        if assembler_config and hasattr(assembler_config, "protocols"):
            assembler_protocols = assembler_config.protocols

        id_map = mg_cfg.game.id_map()
        tag_names_list = id_map.tag_names()
        actions_list = mg_cfg.game.actions.actions()

        return PolicyEnvInterface(
            obs_features=id_map.features(),
            tags=tag_names_list,
            action_names=[a.name for a in actions_list],
            num_agents=mg_cfg.game.num_agents,
            observation_shape=(mg_cfg.game.obs.num_tokens, mg_cfg.game.obs.token_dim),
            obs_width=mg_cfg.game.obs.width,
            obs_height=mg_cfg.game.obs.height,
            assembler_protocols=assembler_protocols,
        )

    def to_json(self) -> str:
        """Convert PolicyEnvInterface to JSON."""
        # TODO: Andre: replace this with `.model_dump(mode="json")`, now that it supports all fields
        payload = self.model_dump(mode="json", include={"num_agents", "obs_width", "obs_height", "tags"})
        payload["actions"] = self.action_names
        payload["obs_features"] = [feature.model_dump(mode="json") for feature in self.obs_features]
        payload["assembler_protocols"] = [
            {
                "input_resources": getattr(proto, "input_resources", {}) or {},
                "output_resources": getattr(proto, "output_resources", {}) or {},
            }
            for proto in self.assembler_protocols
        ]
        return json.dumps(payload)
