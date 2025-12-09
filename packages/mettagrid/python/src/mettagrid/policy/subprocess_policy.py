"""Subprocess-isolated policy loading for untrusted user submissions.

This module provides subprocess isolation for loading and running user-submitted
policies. The user's code runs in a separate process with controlled PYTHONPATH,
preventing namespace conflicts with installed packages.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import pickle
import sys
import traceback
from pathlib import Path
from typing import Any, Optional

from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy, PolicySpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation

logger = logging.getLogger(__name__)

_CMD_INIT = "init"
_CMD_STEP = "step"
_CMD_RESET = "reset"
_CMD_SHUTDOWN = "shutdown"


def _policy_worker(
    extraction_root: str,
    cmd_queue: mp.Queue,
    response_queue: mp.Queue,
) -> None:
    """Subprocess entry point that loads and runs user policy in isolation.

    This function runs in a subprocess with the user's extraction directory
    at the front of sys.path, ensuring their code takes precedence over
    any installed packages with conflicting names.
    """
    policy: Optional[MultiAgentPolicy] = None
    agent_policies: dict[int, AgentPolicy] = {}

    extraction_path = Path(extraction_root)
    sys.path.insert(0, str(extraction_path))

    while True:
        try:
            cmd = cmd_queue.get()
            if cmd is None or cmd[0] == _CMD_SHUTDOWN:
                response_queue.put(("ok", None))
                break

            cmd_type = cmd[0]

            if cmd_type == _CMD_INIT:
                _, policy_env_info_data, class_path, init_kwargs, data_path = cmd
                try:
                    policy_env_info = pickle.loads(policy_env_info_data)
                    from mettagrid.policy.loader import initialize_or_load_policy

                    spec = PolicySpec(
                        class_path=class_path,
                        init_kwargs=init_kwargs or {},
                        data_path=data_path,
                    )
                    policy = initialize_or_load_policy(policy_env_info, spec)
                    response_queue.put(("ok", None))
                except Exception as e:
                    tb = traceback.format_exc()
                    response_queue.put(("error", f"{e}\n{tb}"))

            elif cmd_type == _CMD_STEP:
                _, agent_id, obs_data = cmd
                try:
                    if policy is None:
                        raise RuntimeError("Policy not initialized")
                    obs = pickle.loads(obs_data)
                    if agent_id not in agent_policies:
                        agent_policies[agent_id] = policy.agent_policy(agent_id)
                    action = agent_policies[agent_id].step(obs)
                    response_queue.put(("ok", action.name))
                except Exception as e:
                    tb = traceback.format_exc()
                    response_queue.put(("error", f"{e}\n{tb}"))

            elif cmd_type == _CMD_RESET:
                _, agent_id = cmd
                try:
                    if agent_id is not None and agent_id in agent_policies:
                        agent_policies[agent_id].reset()
                    elif policy is not None:
                        policy.reset()
                        agent_policies.clear()
                    response_queue.put(("ok", None))
                except Exception as e:
                    tb = traceback.format_exc()
                    response_queue.put(("error", f"{e}\n{tb}"))

            else:
                response_queue.put(("error", f"Unknown command: {cmd_type}"))

        except Exception as e:
            tb = traceback.format_exc()
            response_queue.put(("error", f"Worker error: {e}\n{tb}"))


class SubprocessPolicyProxy(MultiAgentPolicy):
    """Proxy that runs a user policy in an isolated subprocess.

    This class wraps a user-submitted policy and runs it in a separate process
    with controlled sys.path, preventing namespace conflicts between user code
    and installed packages.
    """

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        extraction_root: Path,
        policy_spec: PolicySpec,
        timeout: float = 30.0,
    ):
        super().__init__(policy_env_info)
        self._extraction_root = extraction_root
        self._policy_spec = policy_spec
        self._timeout = timeout
        self._process: Optional[mp.Process] = None
        self._cmd_queue: Optional[mp.Queue] = None
        self._response_queue: Optional[mp.Queue] = None
        self._agent_proxies: dict[int, SubprocessAgentPolicy] = {}
        self._start_worker()
        self._init_policy()

    def _start_worker(self) -> None:
        ctx = mp.get_context("spawn")
        self._cmd_queue = ctx.Queue()
        self._response_queue = ctx.Queue()
        self._process = ctx.Process(
            target=_policy_worker,
            args=(str(self._extraction_root), self._cmd_queue, self._response_queue),
            daemon=True,
        )
        self._process.start()
        logger.info(f"Started subprocess policy worker (pid={self._process.pid})")

    def _init_policy(self) -> None:
        policy_env_info_data = pickle.dumps(self._policy_env_info)
        self._send_command(
            (
                _CMD_INIT,
                policy_env_info_data,
                self._policy_spec.class_path,
                self._policy_spec.init_kwargs,
                self._policy_spec.data_path,
            )
        )

    def _send_command(self, cmd: tuple) -> Any:
        if self._cmd_queue is None or self._response_queue is None:
            raise RuntimeError("Subprocess not started")
        if self._process is None or not self._process.is_alive():
            raise RuntimeError("Subprocess has terminated")

        self._cmd_queue.put(cmd)
        try:
            status, result = self._response_queue.get(timeout=self._timeout)
        except Exception as e:
            self._shutdown()
            raise RuntimeError(f"Subprocess communication timeout/error: {e}") from e

        if status == "error":
            raise RuntimeError(f"Subprocess error: {result}")
        return result

    def _shutdown(self) -> None:
        if self._cmd_queue is not None:
            try:
                self._cmd_queue.put((_CMD_SHUTDOWN,))
            except Exception:
                pass
        if self._process is not None:
            self._process.join(timeout=2.0)
            if self._process.is_alive():
                self._process.terminate()
                self._process.join(timeout=1.0)
                if self._process.is_alive():
                    self._process.kill()
            self._process = None
        self._cmd_queue = None
        self._response_queue = None

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        if agent_id not in self._agent_proxies:
            self._agent_proxies[agent_id] = SubprocessAgentPolicy(self, agent_id)
        return self._agent_proxies[agent_id]

    def step_for_agent(self, agent_id: int, obs: AgentObservation) -> Action:
        obs_data = pickle.dumps(obs)
        action_name = self._send_command((_CMD_STEP, agent_id, obs_data))
        return Action(name=action_name)

    def reset(self) -> None:
        self._send_command((_CMD_RESET, None))

    def reset_agent(self, agent_id: int) -> None:
        self._send_command((_CMD_RESET, agent_id))

    def __del__(self) -> None:
        self._shutdown()


class SubprocessAgentPolicy(AgentPolicy):
    """Agent policy that forwards calls to subprocess."""

    def __init__(self, parent: SubprocessPolicyProxy, agent_id: int):
        super().__init__(parent.policy_env_info)
        self._parent = parent
        self._agent_id = agent_id

    def step(self, obs: AgentObservation) -> Action:
        return self._parent.step_for_agent(self._agent_id, obs)

    def reset(self, simulation=None) -> None:
        self._parent.reset_agent(self._agent_id)


def load_policy_isolated(
    policy_env_info: PolicyEnvInterface,
    extraction_root: Path,
    policy_spec: PolicySpec,
    timeout: float = 30.0,
) -> MultiAgentPolicy:
    """Load a policy in an isolated subprocess.

    Args:
        policy_env_info: Environment interface for the policy
        extraction_root: Directory containing the extracted submission
        policy_spec: Policy specification (class_path, data_path, init_kwargs)
        timeout: Timeout in seconds for subprocess communication

    Returns:
        A MultiAgentPolicy proxy that runs the actual policy in a subprocess
    """
    return SubprocessPolicyProxy(
        policy_env_info=policy_env_info,
        extraction_root=extraction_root,
        policy_spec=policy_spec,
        timeout=timeout,
    )
