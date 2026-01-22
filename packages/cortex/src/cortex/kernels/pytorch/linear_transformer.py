"""PyTorch reference implementation of linear attention (Transformers are RNNs)."""

from __future__ import annotations

from typing import Tuple

import torch
import torch.nn.functional as F


def linear_transformer_pytorch(
    q: torch.Tensor,
    k: torch.Tensor,
    v: torch.Tensor,
    s: torch.Tensor,
    z: torch.Tensor,
    resets_bt: torch.Tensor,
    eps: float,
) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Compute linear attention with recurrent state updates.

    Args:
        q, k, v: [B, T, Hh, Dh]
        s: [B, Hh, Dh, Dh] running sum of key/value outer products
        z: [B, Hh, Dh] running sum of keys
        resets_bt: [B, T] reset mask (1 resets before step)
    """
    B, T, Hh, Dh = q.shape
    y = torch.zeros(B, T, Hh, Dh, device=q.device, dtype=q.dtype)

    for t in range(T):
        reset_mask_bool = resets_bt[:, t].to(dtype=torch.bool, device=q.device)
        if reset_mask_bool.any():
            reset_mask = reset_mask_bool.to(dtype=q.dtype)
            s = s * (1.0 - reset_mask.view(B, 1, 1, 1))
            z = z * (1.0 - reset_mask.view(B, 1, 1))

        q_t = F.elu(q[:, t]) + 1.0
        k_t = F.elu(k[:, t]) + 1.0
        v_t = v[:, t]

        s = s + k_t.unsqueeze(-1) * v_t.unsqueeze(-2)
        z = z + k_t

        denom = torch.sum(q_t * z, dim=-1, keepdim=True) + eps
        numer = torch.einsum("bhd,bhde->bhe", q_t, s)
        y[:, t] = numer / denom

    return y, s, z


__all__ = ["linear_transformer_pytorch"]
