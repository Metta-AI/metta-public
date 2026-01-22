"""PyTorch reference implementation of the DeltaNet delta rule."""

from __future__ import annotations

from typing import Tuple

import torch
import torch.nn.functional as F


def delta_rule_pytorch(
    q: torch.Tensor,
    k: torch.Tensor,
    v: torch.Tensor,
    beta: torch.Tensor,
    s: torch.Tensor,
    resets_bt: torch.Tensor,
    eps: float,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """Compute delta rule attention with recurrent memory updates.

    Args:
        q, k, v, beta: [B, T, Hh, Dh]
        s: [B, Hh, Dh, Dh] memory matrix (value_dim x key_dim per head)
        resets_bt: [B, T] reset mask (1 resets before step)
    """
    B, T, Hh, Dh = q.shape
    y = torch.zeros(B, T, Hh, Dh, device=q.device, dtype=q.dtype)

    for t in range(T):
        reset_mask_bool = resets_bt[:, t].to(dtype=torch.bool, device=q.device)
        if reset_mask_bool.any():
            reset_mask = reset_mask_bool.to(dtype=q.dtype)
            s = s * (1.0 - reset_mask.view(B, 1, 1, 1))

        q_t = F.silu(q[:, t])
        k_t = F.silu(k[:, t])
        q_t = q_t / (q_t.norm(dim=-1, keepdim=True) + eps)
        k_t = k_t / (k_t.norm(dim=-1, keepdim=True) + eps)

        v_t = v[:, t]
        beta_t = torch.sigmoid(beta[:, t])

        v_old = torch.einsum("bhde,bhe->bhd", s, k_t)
        v_new = v_old + beta_t * (v_t - v_old)
        s = s + (v_new - v_old).unsqueeze(-1) * k_t.unsqueeze(-2)

        y[:, t] = torch.einsum("bhde,bhe->bhd", s, q_t)

    return y, s


__all__ = ["delta_rule_pytorch"]
