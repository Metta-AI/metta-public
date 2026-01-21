from __future__ import annotations

from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation


class CoggernautNetwork(nn.Module):

    def __init__(
        self,
        obs_shape: tuple[int, ...],
        num_actions: int,
        hidden_size: int = 128,
        num_heads: int = 4,
        num_queries: int = 8,
    ):
        super().__init__()
        self.hidden_size = hidden_size
        self.num_heads = num_heads
        self.num_queries = num_queries

        self.coord_embed = nn.Embedding(256, hidden_size)
        self.attr_embed = nn.Embedding(256, hidden_size, padding_idx=255)

        self.queries = nn.Parameter(torch.randn(1, num_queries, hidden_size))
        nn.init.trunc_normal_(self.queries, std=0.02)

        self.cross_attn = nn.MultiheadAttention(
            embed_dim=hidden_size,
            num_heads=num_heads,
            batch_first=True,
        )
        self.norm = nn.LayerNorm(hidden_size)

        self.actor = nn.Sequential(
            nn.Linear(hidden_size, hidden_size),
            nn.ReLU(),
            nn.Linear(hidden_size, num_actions),
        )
        self.critic = nn.Sequential(
            nn.Linear(hidden_size, hidden_size),
            nn.ReLU(),
            nn.Linear(hidden_size, 1),
        )

    def forward_eval(
        self, x: torch.Tensor, state: Any = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        B = x.shape[0]

        coords = x[..., 0].long()  # [B, M]
        attrs = x[..., 1].long()   # [B, M]
        values = x[..., 2].float() / 255.0  # [B, M] normalized

        pad_mask = coords == 255  # [B, M]

        coord_emb = self.coord_embed(coords)  # [B, M, H]
        attr_emb = self.attr_embed(attrs)     # [B, M, H]
        tokens = coord_emb + attr_emb         # [B, M, H]
        tokens = tokens * values.unsqueeze(-1)  # Scale by value

        tokens = tokens.masked_fill(pad_mask.unsqueeze(-1), 0.0)

        queries = self.queries.expand(B, -1, -1)  # [B, Q, H]
        attn_out, _ = self.cross_attn(
            query=queries,
            key=tokens,
            value=tokens,
            key_padding_mask=pad_mask,
        )  # [B, Q, H]

        hidden = attn_out.mean(dim=1)  # [B, H]
        hidden = self.norm(hidden)

        logits = self.actor(hidden)
        values = self.critic(hidden)

        return logits, values

    def forward(
        self, x: torch.Tensor, state: Any = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        return self.forward_eval(x, state)


class CoggernautAgentPolicy(AgentPolicy):

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        network: CoggernautNetwork,
        device: torch.device,
        obs_shape: tuple[int, ...],
    ):
        super().__init__(policy_env_info)
        self._network = network
        self._action_names = policy_env_info.action_names
        self._device = device
        self._obs_shape = obs_shape

    def _obs_to_tensor(self, obs: AgentObservation) -> torch.Tensor:
        """Convert AgentObservation to tensor."""
        num_tokens, token_dim = self._obs_shape
        obs_array = np.full((num_tokens, token_dim), fill_value=255, dtype=np.uint8)

        for idx, token in enumerate(obs.tokens):
            if idx >= num_tokens:
                break
            token_values = token.raw_token
            obs_array[idx, : len(token_values)] = token_values

        return torch.tensor(obs_array, device=self._device, dtype=torch.uint8)

    def step(self, obs: AgentObservation) -> Action:
        if isinstance(obs, np.ndarray):
            obs_tensor = torch.tensor(obs, device=self._device)
        else:
            obs_tensor = self._obs_to_tensor(obs)

        obs_tensor = obs_tensor.unsqueeze(0)

        with torch.no_grad():
            self._network.eval()
            logits, _ = self._network.forward_eval(obs_tensor)
            action_idx = int(logits.argmax(dim=-1).item())

        try:
            return Action(name=self._action_names[action_idx])
        except IndexError:
            return Action(name="noop")


class Coggernaut(MultiAgentPolicy):
    """The Coggernaut - Simple ViT Policy."""

    short_names = ["coggernaut"]

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        hidden_size: int = 128,
        num_heads: int = 4,
        num_queries: int = 8,
        device: str | torch.device | None = None,
        **kwargs,
    ):
        super().__init__(policy_env_info, **kwargs)

        self._obs_shape = policy_env_info.observation_space.shape
        num_actions = len(policy_env_info.action_names)

        self._network = CoggernautNetwork(
            obs_shape=self._obs_shape,
            num_actions=num_actions,
            hidden_size=hidden_size,
            num_heads=num_heads,
            num_queries=num_queries,
        )

        if device is not None:
            self._network = self._network.to(torch.device(device))

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        device = next(self._network.parameters()).device
        return CoggernautAgentPolicy(
            self._policy_env_info,
            self._network,
            device,
            self._obs_shape,
        )

    def network(self) -> nn.Module:
        return self._network

    def is_recurrent(self) -> bool:
        return False

    def load_policy_data(self, path: str) -> None:
        device = next(self._network.parameters()).device
        state_dict = torch.load(path, map_location=device, weights_only=True)
        self._network.load_state_dict(state_dict)

    def save_policy_data(self, path: str) -> None:
        torch.save(self._network.state_dict(), path)
