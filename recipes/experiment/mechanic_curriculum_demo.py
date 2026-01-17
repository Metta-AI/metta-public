"""Demo recipe for mechanic-based curriculum.

This recipe demonstrates how to use the mechanic curriculum system
to automatically promote game mechanics during training.
"""

from metta.agent.policies.vit import ViTDefaultConfig
from metta.cogworks.curriculum import CurriculumConfig, SingleTaskGenerator
from metta.cogworks.curriculum.mechanic_curriculum import MechanicCurriculumConfig
from metta.cogworks.curriculum.mechanics import GameMechanic, get_mechanics
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.sim.simulation_config import SimulationConfig
from metta.tools.train import TrainTool
from mettagrid.builder.envs import make_arena


def mettagrid(num_agents: int = 24):
    """Create base arena environment."""
    return make_arena(num_agents=num_agents)


def make_curriculum(batch_size: int = 2) -> CurriculumConfig:
    """Create mechanic-based curriculum.

    Args:
        batch_size: Number of mechanics to promote at once

    Returns:
        CurriculumConfig with mechanic algorithm
    """
    arena_env = mettagrid()

    return CurriculumConfig(
        task_generator=SingleTaskGenerator.Config(env=arena_env),
        algorithm_config=MechanicCurriculumConfig(
            batch_size=batch_size,
            ema_alpha=0.1,  # Smooth usage tracking
        ),
    )


def make_custom_curriculum() -> CurriculumConfig:
    """Create curriculum with custom mechanics.

    Example of defining custom mechanics for specific training goals.
    """
    arena_env = mettagrid()

    # Define custom mechanics subset
    custom_mechanics = [
        # Focus on resource gathering first
        GameMechanic(
            name="collect_ore",
            stat_keys=["agent.ore_red.gained"],
            threshold=3.0,
            use_more_fn=lambda cfg: cfg,
        ),
        # Then assembler usage
        GameMechanic(
            name="use_assembler",
            stat_keys=["game.assembler.uses"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
        ),
        # Finally combat
        GameMechanic(
            name="attack",
            stat_keys=["agent.attack_count"],
            threshold=0.5,
            use_more_fn=lambda cfg: cfg,
        ),
    ]

    # Note: custom_mechanics would need to be passed to the algorithm
    # This is a demonstration of the pattern
    _ = custom_mechanics  # Silence unused warning

    return CurriculumConfig(
        task_generator=SingleTaskGenerator.Config(env=arena_env),
        algorithm_config=MechanicCurriculumConfig(
            batch_size=1,  # One mechanic at a time
            ema_alpha=0.05,  # Slower graduation
        ),
    )


def simulations():
    """Evaluation simulations."""
    env = mettagrid()
    return [
        SimulationConfig(suite="mechanic_demo", name="basic", env=env),
    ]


def train(batch_size: int = 2) -> TrainTool:
    """Training with mechanic curriculum.

    Args:
        batch_size: Number of mechanics to promote simultaneously
    """
    return TrainTool(
        trainer=TrainerConfig(total_timesteps=10_000_000),
        training_env=TrainingEnvironmentConfig(curriculum=make_curriculum(batch_size)),
        evaluator=EvaluatorConfig(simulations=simulations()),
        policy_architecture=ViTDefaultConfig(),
    )


def train_ci() -> TrainTool:
    """Minimal training for CI."""
    return TrainTool(
        trainer=TrainerConfig(total_timesteps=100),
        training_env=TrainingEnvironmentConfig(
            curriculum=make_curriculum(batch_size=1),
            vectorization="serial",
        ),
        evaluator=EvaluatorConfig(evaluate_local=False, evaluate_remote=False),
        policy_architecture=ViTDefaultConfig(),
    )


# Export default mechanics for reference
default_mechanics = get_mechanics
