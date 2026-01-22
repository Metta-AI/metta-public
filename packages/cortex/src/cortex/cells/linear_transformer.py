"""Linear Transformer attention cell with recurrent linear attention state."""

from __future__ import annotations

from typing import Optional, Tuple

import torch
import torch.nn as nn
from tensordict import TensorDict

from cortex.cells.base import MemoryCell
from cortex.cells.registry import register_cell
from cortex.config import LinearTransformerCellConfig
from cortex.kernels.pytorch.linear_transformer import linear_transformer_pytorch
from cortex.types import MaybeState, ResetMask, Tensor


@register_cell(LinearTransformerCellConfig)
class LinearTransformerCell(MemoryCell):
    """Linear attention cell as described in 'Transformers are RNNs'."""

    def __init__(self, cfg: LinearTransformerCellConfig) -> None:
        if cfg.hidden_size is None:
            raise ValueError("LinearTransformerCellConfig.hidden_size must be specified")

        super().__init__(hidden_size=cfg.hidden_size)
        self.cfg = cfg

        self.n_heads = int(cfg.n_heads)
        self.d_head = int(cfg.head_dim or (cfg.hidden_size // self.n_heads))
        if self.d_head * self.n_heads != cfg.hidden_size:
            raise ValueError("hidden_size must be divisible by n_heads (or specify head_dim)")

        proj_in = cfg.hidden_size
        proj_out = self.n_heads * self.d_head
        use_bias = cfg.use_bias

        self.q_proj = nn.Linear(proj_in, proj_out, bias=use_bias)
        self.k_proj = nn.Linear(proj_in, proj_out, bias=use_bias)
        self.v_proj = nn.Linear(proj_in, proj_out, bias=use_bias)
        self.o_proj = nn.Linear(proj_out, proj_in, bias=use_bias)

        self.eps = float(cfg.eps)
        self.out_drop = nn.Dropout(cfg.out_dropout)

        self.reset_parameters()

    def reset_parameters(self) -> None:
        nn.init.xavier_uniform_(self.q_proj.weight)
        nn.init.xavier_uniform_(self.k_proj.weight)
        nn.init.xavier_uniform_(self.v_proj.weight)
        nn.init.xavier_uniform_(self.o_proj.weight)
        if self.q_proj.bias is not None:
            nn.init.zeros_(self.q_proj.bias)
        if self.k_proj.bias is not None:
            nn.init.zeros_(self.k_proj.bias)
        if self.v_proj.bias is not None:
            nn.init.zeros_(self.v_proj.bias)
        if self.o_proj.bias is not None:
            nn.init.zeros_(self.o_proj.bias)

    def init_state(self, batch: int, *, device: torch.device | str, dtype: torch.dtype) -> TensorDict:
        B = int(batch)
        s = torch.zeros(B, self.n_heads, self.d_head, self.d_head, device=device, dtype=dtype)
        z = torch.zeros(B, self.n_heads, self.d_head, device=device, dtype=dtype)
        return TensorDict({"s": s, "z": z}, batch_size=[B])

    def forward(
        self,
        x: Tensor,
        state: MaybeState,
        *,
        resets: Optional[ResetMask] = None,
    ) -> Tuple[Tensor, MaybeState]:
        is_step = x.dim() == 2
        if is_step:
            x_seq = x.unsqueeze(1)
        else:
            x_seq = x

        B, T, H = x_seq.shape
        if H != self.hidden_size:
            raise ValueError(f"Expected last dim {self.hidden_size}, got {H}")

        if state is None or "s" not in state.keys() or "z" not in state.keys():
            st = self.init_state(B, device=x_seq.device, dtype=x_seq.dtype)
        else:
            st = state

        s = st.get("s")
        z = st.get("z")
        if s is None or z is None or s.shape[0] != B:
            st = self.init_state(B, device=x_seq.device, dtype=x_seq.dtype)
            s = st.get("s")
            z = st.get("z")
        assert s is not None and z is not None

        resets_bt = self._normalize_resets(resets, B, T, x_seq.device)

        q_lin = self.q_proj(x_seq).view(B, T, self.n_heads, self.d_head)
        k_lin = self.k_proj(x_seq).view(B, T, self.n_heads, self.d_head)
        v_lin = self.v_proj(x_seq).view(B, T, self.n_heads, self.d_head)

        y, s_new, z_new = linear_transformer_pytorch(
            q_lin,
            k_lin,
            v_lin,
            s,
            z,
            resets_bt,
            self.eps,
        )

        y = y.reshape(B, T, self.n_heads * self.d_head)
        y = self.o_proj(y)
        y = self.out_drop(y)
        y_out: Tensor = y.squeeze(1) if is_step else y

        new_state = TensorDict(
            {"s": s_new, "z": z_new},
            batch_size=[B],
        )

        return y_out, new_state

    def reset_state(self, state: MaybeState, mask: ResetMask) -> MaybeState:
        if state is None:
            return None

        s = state.get("s")
        z = state.get("z")
        if s is None or z is None:
            return state

        mask_tensor = mask
        if mask_tensor.dtype != torch.bool:
            mask_tensor = mask_tensor != 0
        if mask_tensor.dim() > 1:
            mask_tensor = mask_tensor.any(dim=-1)
        mask_tensor = mask_tensor.view(-1)
        if mask_tensor.shape[0] != s.shape[0]:
            raise ValueError(
                f"Reset mask batch {mask_tensor.shape[0]} does not match state batch {s.shape[0]}",
            )

        if not mask_tensor.any():
            return state

        s_new = s.clone()
        z_new = z.clone()
        s_new[mask_tensor] = 0.0
        z_new[mask_tensor] = 0.0
        return TensorDict({"s": s_new, "z": z_new}, batch_size=state.batch_size)

    def _normalize_resets(
        self,
        resets: Optional[ResetMask],
        batch_size: int,
        seq_len: int,
        device: torch.device,
    ) -> torch.Tensor:
        if resets is None:
            return torch.zeros(batch_size, seq_len, device=device, dtype=torch.long)

        resets_bt = resets.to(device=device)
        if resets_bt.dtype == torch.bool:
            resets_bt = resets_bt.long()
        elif resets_bt.dtype.is_floating_point:
            resets_bt = (resets_bt > 0).long()
        else:
            resets_bt = resets_bt.long()

        if resets_bt.shape == (batch_size,) and seq_len == 1:
            resets_bt = resets_bt.view(batch_size, 1)

        if resets_bt.shape != (batch_size, seq_len):
            raise ValueError(f"resets tensor must have shape {(batch_size, seq_len)}, got {resets_bt.shape}")

        return resets_bt


__all__ = ["LinearTransformerCell"]
