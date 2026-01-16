"""Tests for StatsValue config."""

from mettagrid.config.obs_config import GlobalObsConfig, StatsSource, StatsValue


def test_stats_source_enum():
    """Test StatsSource enum values."""
    assert StatsSource.OWN.value == "own"
    assert StatsSource.GLOBAL.value == "global"
    assert StatsSource.COLLECTIVE.value == "collective"


def test_stats_value_defaults():
    """Test StatsValue default values."""
    sv = StatsValue(name="carbon.gained")
    assert sv.name == "carbon.gained"
    assert sv.source == StatsSource.OWN
    assert sv.delta is False


def test_stats_value_with_all_fields():
    """Test StatsValue with all fields specified."""
    sv = StatsValue(name="aligned.assembler.held", source=StatsSource.COLLECTIVE, delta=True)
    assert sv.name == "aligned.assembler.held"
    assert sv.source == StatsSource.COLLECTIVE
    assert sv.delta is True


def test_global_obs_config_stats_obs_default():
    """Test GlobalObsConfig stats_obs defaults to empty list."""
    config = GlobalObsConfig()
    assert config.stats_obs == []


def test_global_obs_config_with_stats_obs():
    """Test GlobalObsConfig with stats_obs specified."""
    config = GlobalObsConfig(
        stats_obs=[
            StatsValue(name="carbon.gained"),
            StatsValue(name="tokens_written", source=StatsSource.GLOBAL),
        ]
    )
    assert len(config.stats_obs) == 2
    assert config.stats_obs[0].name == "carbon.gained"
    assert config.stats_obs[1].source == StatsSource.GLOBAL
