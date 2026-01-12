#!/usr/bin/env python3
"""
GPU availability and minimal training tests.

These tests verify that CUDA is available and functional, and that basic
training operations work on GPU hardware.
"""

from pathlib import Path

import pytest
import torch


@pytest.mark.gpu
def test_tensor_cuda_operations():
    """Verify basic tensor operations work on GPU."""
    assert torch.cuda.is_available(), "CUDA is not available"

    # Create tensor and move to GPU
    cpu_tensor = torch.randn(32, 32)
    gpu_tensor = cpu_tensor.cuda()

    assert gpu_tensor.is_cuda, "Tensor not on GPU"
    assert gpu_tensor.device.type == "cuda"

    # Basic operations
    result = gpu_tensor @ gpu_tensor.T
    assert result.is_cuda, "Result not on GPU"


@pytest.mark.gpu
def test_minimal_gpu_training(tmp_path: Path):
    """Run minimal training loop on GPU."""
    assert torch.cuda.is_available(), "CUDA is not available"

    from tests.helpers.fast_train_tool import create_minimal_training_setup, run_fast_train_tool

    trainer_cfg, training_env_cfg, policy_cfg, system_cfg = create_minimal_training_setup(tmp_path)

    # Override device to CUDA
    system_cfg.device = "cuda"

    checkpoint_manager = run_fast_train_tool(
        run_name="gpu_test",
        system_cfg=system_cfg,
        trainer_cfg=trainer_cfg,
        training_env_cfg=training_env_cfg,
        policy_cfg=policy_cfg,
    )

    assert checkpoint_manager.checkpoint_dir.exists(), "Checkpoint directory not created"
