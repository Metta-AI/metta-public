from cogames.cogs_vs_clips.missions import (
    HarvestMission,
    make_game,
)
from cogames.cogs_vs_clips.variants import InventoryHeartTuneVariant
from mettagrid.config.mettagrid_config import MettaGridConfig


def test_make_cogs_vs_clips_scenario():
    """Test that make_cogs_vs_clips_scenario creates a valid configuration."""
    # Create the scenario
    config = make_game()

    # Verify it returns a MettaGridConfig
    assert isinstance(config, MettaGridConfig)


def test_inventory_heart_tune_caps_initial_inventory_to_limits():
    mission = HarvestMission.with_variants([InventoryHeartTuneVariant(hearts=20)])
    env = mission.make_env()
    agent = env.game.agent

    # Find energy limit from inventory.limits
    energy_limit = agent.inventory.get_limit("energy")
    assert agent.inventory.initial["energy"] == energy_limit
