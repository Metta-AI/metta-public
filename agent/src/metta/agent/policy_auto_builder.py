import logging
from collections import OrderedDict
from contextlib import ExitStack
from functools import partial
from typing import Any, Optional

import torch
from tensordict import TensorDict
from tensordict.nn import TensorDictSequential
from torch.nn.parameter import UninitializedParameter
from torchrl.data import Composite, UnboundedDiscrete

from metta.agent.checkpoint.loading import resolve_checkpoint_path
from metta.agent.policy import Policy
from metta.rl.policy_artifact import load_policy_artifact
from mettagrid.base_config import Config
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

logger = logging.getLogger("metta_agent")


def log_on_master_with_level(log_level: str | int, *args, **argv) -> None:
    if not torch.distributed.is_initialized() or torch.distributed.get_rank() == 0:
        logger.log(log_level, *args, **argv)


log_on_master = partial(log_on_master_with_level, logging.INFO)


class PolicyAutoBuilder(Policy):
    """Generic policy builder for use with configs."""

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        config: Config | None = None,
        *,
        checkpoint_path: str | None = None,
        checkpoint_uri: str | None = None,
        device: str | torch.device | None = None,
        strict: bool = True,
    ):
        super().__init__(policy_env_info)
        if config is None:
            raise ValueError(
                "PolicyAutoBuilder requires a PolicyArchitecture config; "
                "ensure your checkpoint includes policy_architecture or pass init_kwargs.policy_architecture"
            )
        self.config = config
        self._load_strict = strict
        self._checkpoint_path = resolve_checkpoint_path(checkpoint_path or checkpoint_uri) if (
            checkpoint_path or checkpoint_uri
        ) else None

        self.components = OrderedDict()
        for component_config in self.config.components:
            name = component_config.name
            self.components[name] = component_config.make_component(policy_env_info)

        self.action_probs = self.config.action_probs_config.make_component()
        self._sequential_network = TensorDictSequential(self.components, inplace=True)
        self._sdpa_context = ExitStack()

        self._total_params = sum(
            param.numel()
            for param in self.parameters()
            if param.requires_grad and not isinstance(param, UninitializedParameter)
        )

        if device is not None:
            self.to(torch.device(device))

        self._load_checkpoint_if_present()

    def forward(self, td: TensorDict, action: Optional[torch.Tensor] = None) -> TensorDict:
        td = self._sequential_network(td)
        self.action_probs(td, action)
        # Only flatten values if they exist (GRPO policies don't have critic networks)
        if "values" in td.keys():
            td["values"] = td["values"].flatten()
        return td

    def initialize_to_environment(
        self,
        policy_env_info: PolicyEnvInterface,
        device: torch.device,
    ):
        self.to(device)
        if device.type == "cuda":
            self._configure_sdp()
            torch.backends.cuda.matmul.fp32_precision = "tf32"  # type: ignore[attr-defined]
            torch.backends.cudnn.conv.fp32_precision = "tf32"  # type: ignore[attr-defined]
        logs = []
        for _, value in self.components.items():
            if hasattr(value, "initialize_to_environment"):
                logs.append(value.initialize_to_environment(policy_env_info, device))
        if hasattr(self, "action_probs"):
            if hasattr(self.action_probs, "initialize_to_environment"):
                self.action_probs.initialize_to_environment(policy_env_info, device)

        for log in logs:
            if log is not None:
                log_on_master_with_level(logging.DEBUG, log)

    def _configure_sdp(self) -> None:
        self._sdpa_context.close()
        self._sdpa_context = ExitStack()

        configured = False

        nn_attention = getattr(torch.nn, "attention", None)
        sdpa_kernel = getattr(nn_attention, "sdpa_kernel", None)
        if callable(sdpa_kernel):
            configured = self._enter_sdp_context(
                sdpa_kernel,
                backends=[
                    nn_attention.SDPBackend.FLASH_ATTENTION,
                    nn_attention.SDPBackend.EFFICIENT_ATTENTION,
                    nn_attention.SDPBackend.MATH,
                ],
            )

        if configured:
            return

        cuda_backends = getattr(torch.backends, "cuda", None)
        sdp_kernel = getattr(cuda_backends, "sdp_kernel", None) if cuda_backends else None
        if callable(sdp_kernel):
            configured = self._enter_sdp_context(
                sdp_kernel,
                enable_flash=True,
                enable_mem_efficient=True,
                enable_math=True,
            )

        if configured or not cuda_backends:
            return

        for attr in ("enable_flash_sdp", "enable_mem_efficient_sdp", "enable_math_sdp"):
            fn = getattr(cuda_backends, attr, None)
            if callable(fn):
                fn(True)

    def _enter_sdp_context(self, fn, *args, **kwargs) -> bool:
        try:
            self._sdpa_context.enter_context(fn(*args, **kwargs))
            return True
        except RuntimeError:
            return False

    def __getstate__(self) -> dict[str, Any]:
        state = self.__dict__.copy()
        state["_sdpa_context"] = None
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._sdpa_context = ExitStack()

    def reset_memory(self):
        for _, value in self.components.items():
            if hasattr(value, "reset_memory"):
                value.reset_memory()

    @property
    def total_params(self):
        if hasattr(self, "_total_params"):
            return self._total_params

        params = list(self.parameters())
        skipped_lazy_params = sum(isinstance(param, UninitializedParameter) for param in params)
        self._total_params = sum(param.numel() for param in params if not isinstance(param, UninitializedParameter))

        if skipped_lazy_params:
            log_on_master(
                "Skipped %d uninitialized parameters when logging model size.",
                skipped_lazy_params,
            )

        return self._total_params

    def _load_checkpoint_if_present(self) -> None:
        """Load weights from a resolved checkpoint if provided."""
        if self._checkpoint_path is None:
            return

        artifact = load_policy_artifact(self._checkpoint_path)
        state_dict = getattr(artifact, "state_dict", None)
        if state_dict is None:
            embedded_policy = getattr(artifact, "policy", None)
            if embedded_policy is None:
                msg = f"No state dict found in checkpoint: {self._checkpoint_path}"
                raise ValueError(msg)
            state_dict = embedded_policy.state_dict()

        missing, unexpected = self.load_state_dict(state_dict, strict=self._load_strict)
        if self._load_strict and (missing or unexpected):
            msg = f"Strict loading failed for checkpoint {self._checkpoint_path}. Missing: {missing}, Unexpected: {unexpected}"
            raise RuntimeError(msg)

        log_on_master("Loaded checkpoint from %s", self._checkpoint_path)

    def get_agent_experience_spec(self) -> Composite:
        spec = Composite(
            env_obs=UnboundedDiscrete(shape=torch.Size([200, 3]), dtype=torch.uint8),
        )
        for layer in self.components.values():
            if hasattr(layer, "get_agent_experience_spec"):
                spec.update(layer.get_agent_experience_spec())

        return spec

    def network(self) -> torch.nn.Module:
        """Return the sequential component stack used for inference and training."""
        return self._sequential_network

    @property
    def device(self) -> torch.device:
        return next(self.parameters()).device
