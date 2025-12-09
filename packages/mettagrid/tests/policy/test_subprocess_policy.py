"""Tests for subprocess-isolated policy loading."""

import json
from pathlib import Path

import pytest

from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    GameConfig,
    MettaGridConfig,
    MoveActionConfig,
    NoopActionConfig,
    ObsConfig,
)
from mettagrid.map_builder.random import RandomMapBuilder
from mettagrid.policy.policy import PolicySpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.policy.subprocess_policy import SubprocessPolicyProxy, load_policy_isolated
from mettagrid.simulator import Simulator


@pytest.fixture
def policy_env_info() -> PolicyEnvInterface:
    cfg = MettaGridConfig(
        game=GameConfig(
            num_agents=2,
            obs=ObsConfig(width=3, height=3, num_tokens=50),
            actions=ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig()),
            map_builder=RandomMapBuilder.Config(width=8, height=4, agents=2, seed=42),
        )
    )
    return PolicyEnvInterface.from_mg_cfg(cfg)


@pytest.fixture
def test_policy_dir(tmp_path: Path) -> Path:
    policy_code = """
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation


class TestAgentPolicy(AgentPolicy):
    def step(self, obs: AgentObservation) -> Action:
        return Action(name="noop")


class TestMultiAgentPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, **kwargs):
        super().__init__(policy_env_info)

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        return TestAgentPolicy(self._policy_env_info)
"""
    policy_file = tmp_path / "test_policy.py"
    policy_file.write_text(policy_code)

    policy_spec = {
        "class_path": "test_policy.TestMultiAgentPolicy",
        "init_kwargs": {},
    }
    spec_file = tmp_path / "policy_spec.json"
    spec_file.write_text(json.dumps(policy_spec))

    return tmp_path


class TestSubprocessPolicyProxy:
    def test_load_policy_in_subprocess(self, policy_env_info: PolicyEnvInterface, test_policy_dir: Path):
        spec = PolicySpec(class_path="test_policy.TestMultiAgentPolicy", init_kwargs={})
        policy = load_policy_isolated(
            policy_env_info=policy_env_info,
            extraction_root=test_policy_dir,
            policy_spec=spec,
            timeout=10.0,
        )
        assert isinstance(policy, SubprocessPolicyProxy)

    def test_subprocess_policy_step(self, policy_env_info: PolicyEnvInterface, test_policy_dir: Path):
        spec = PolicySpec(class_path="test_policy.TestMultiAgentPolicy", init_kwargs={})
        policy = load_policy_isolated(
            policy_env_info=policy_env_info,
            extraction_root=test_policy_dir,
            policy_spec=spec,
            timeout=10.0,
        )

        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=2,
                obs=ObsConfig(width=3, height=3, num_tokens=50),
                actions=ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig()),
                map_builder=RandomMapBuilder.Config(width=8, height=4, agents=2, seed=42),
            )
        )
        simulator = Simulator()
        sim = simulator.new_simulation(cfg, seed=42)
        agents = sim.agents()

        agent_policy = policy.agent_policy(0)
        obs = agents[0].observation
        action = agent_policy.step(obs)

        assert action.name == "noop"

    def test_subprocess_policy_multiple_agents(self, policy_env_info: PolicyEnvInterface, test_policy_dir: Path):
        spec = PolicySpec(class_path="test_policy.TestMultiAgentPolicy", init_kwargs={})
        policy = load_policy_isolated(
            policy_env_info=policy_env_info,
            extraction_root=test_policy_dir,
            policy_spec=spec,
            timeout=10.0,
        )

        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=2,
                obs=ObsConfig(width=3, height=3, num_tokens=50),
                actions=ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig()),
                map_builder=RandomMapBuilder.Config(width=8, height=4, agents=2, seed=42),
            )
        )
        simulator = Simulator()
        sim = simulator.new_simulation(cfg, seed=42)
        agents = sim.agents()

        for i in range(2):
            agent_policy = policy.agent_policy(i)
            obs = agents[i].observation
            action = agent_policy.step(obs)
            assert action.name == "noop"


class TestNamespaceIsolation:
    def test_conflicting_module_name(self, policy_env_info: PolicyEnvInterface, tmp_path: Path):
        policy_code = """
import sys

ISOLATION_MARKER = "ISOLATED_SUBPROCESS"

from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation


class IsolatedAgentPolicy(AgentPolicy):
    def step(self, obs: AgentObservation) -> Action:
        return Action(name="noop")


class IsolatedMultiAgentPolicy(MultiAgentPolicy):
    def __init__(self, policy_env_info: PolicyEnvInterface, **kwargs):
        super().__init__(policy_env_info)
        self.isolation_marker = ISOLATION_MARKER

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        return IsolatedAgentPolicy(self._policy_env_info)
"""
        policy_file = tmp_path / "isolated_policy.py"
        policy_file.write_text(policy_code)

        policy_spec = {
            "class_path": "isolated_policy.IsolatedMultiAgentPolicy",
            "init_kwargs": {},
        }
        spec_file = tmp_path / "policy_spec.json"
        spec_file.write_text(json.dumps(policy_spec))

        spec = PolicySpec(class_path="isolated_policy.IsolatedMultiAgentPolicy", init_kwargs={})
        policy = load_policy_isolated(
            policy_env_info=policy_env_info,
            extraction_root=tmp_path,
            policy_spec=spec,
            timeout=10.0,
        )

        assert isinstance(policy, SubprocessPolicyProxy)
        agent_policy = policy.agent_policy(0)
        assert agent_policy is not None
