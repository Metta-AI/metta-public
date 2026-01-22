"""Tests for LinearTransformerCell."""

from __future__ import annotations

import torch
from cortex.cells.linear_transformer import LinearTransformerCell
from cortex.config import LinearTransformerCellConfig
from tensordict import TensorDict


def _device():
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def test_linear_transformer_sequence_shapes_and_state() -> None:
    torch.manual_seed(0)

    device = _device()
    dtype = torch.float32

    B, T, H, NH = 2, 8, 64, 8
    cfg = LinearTransformerCellConfig(
        hidden_size=H,
        n_heads=NH,
        head_dim=None,
        eps=1e-6,
        out_dropout=0.0,
        use_bias=True,
    )
    cell = LinearTransformerCell(cfg).to(device=device, dtype=dtype)
    cell.eval()

    x = torch.randn(B, T, H, device=device, dtype=dtype)
    y, state = cell(x, state=None)

    assert y.shape == (B, T, H)
    assert state is not None and isinstance(state, TensorDict)
    assert "s" in state and "z" in state
    assert state["s"].shape == (B, NH, H // NH, H // NH)
    assert state["z"].shape == (B, NH, H // NH)


def test_linear_transformer_step_vs_sequence_equivalence() -> None:
    torch.manual_seed(123)

    device = _device()
    dtype = torch.float32

    B, T, H, NH = 2, 10, 64, 8
    cfg = LinearTransformerCellConfig(
        hidden_size=H,
        n_heads=NH,
        head_dim=None,
        eps=1e-6,
        out_dropout=0.0,
        use_bias=True,
    )
    cell = LinearTransformerCell(cfg).to(device=device, dtype=dtype)
    cell.eval()

    x = torch.randn(B, T, H, device=device, dtype=dtype)

    with torch.no_grad():
        y_seq, _ = cell(x, state=None)

    y_steps = []
    st = None
    with torch.no_grad():
        for t in range(T):
            y_t, st = cell(x[:, t, :], st)
            y_steps.append(y_t)
    y_step = torch.stack(y_steps, dim=1)

    torch.testing.assert_close(y_seq, y_step, rtol=5e-5, atol=5e-5)


def test_linear_transformer_reset_state() -> None:
    torch.manual_seed(7)

    device = _device()
    dtype = torch.float32

    B, T, H, NH = 3, 4, 32, 4
    cfg = LinearTransformerCellConfig(
        hidden_size=H,
        n_heads=NH,
        head_dim=None,
        eps=1e-6,
        out_dropout=0.0,
        use_bias=True,
    )
    cell = LinearTransformerCell(cfg).to(device=device, dtype=dtype)
    cell.eval()

    x = torch.randn(B, T, H, device=device, dtype=dtype)
    _, st = cell(x, state=None)
    assert st is not None

    mask = torch.zeros(B, device=device, dtype=torch.float32)
    mask[1] = 1.0
    st_reset = cell.reset_state(st, mask)
    assert torch.allclose(st_reset["s"][1], torch.zeros_like(st_reset["s"][1]))
    assert torch.allclose(st_reset["z"][1], torch.zeros_like(st_reset["z"][1]))
