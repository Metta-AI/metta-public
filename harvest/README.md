# Harvest Policy

A production-ready autonomous agent for the Harvest mission in grid-based multi-agent environments.

## Overview

The Harvest Policy is a sophisticated scripted agent that autonomously performs resource gathering, crafting, and delivery tasks in a partially observable grid world. It serves as a baseline for comparing against learned neural network policies.

**Mission Objectives:**
1. Explore the map to discover extractors, stations, and resources
2. Gather resources (carbon, oxygen, germanium, silicon) from extractors
3. Craft hearts at the assembler using collected resources
4. Deposit hearts in the chest
5. Manage energy by recharging at chargers

## Architecture

The system uses a **modular manager architecture** where specialized managers handle distinct concerns:

### Core Components

**HarvestPolicy / HarvestAgentPolicy**
- Entry point and orchestration layer
- Initializes all managers and coordinates their interactions
- Maintains deterministic behavior via seeded RNG

**PhaseManager**
- High-level goal selection (GATHER → ASSEMBLE → DELIVER → RECHARGE)
- Detects mission profile (map size, recharge thresholds)
- Handles phase transitions based on agent state

**PhaseExecutor**
- Executes phase-specific behaviors
- Delegates to specialized managers for navigation, exploration, coordination
- Validates all movements against observation to prevent failures

### Specialized Managers

**PositionTracker**
- Hybrid position estimation: triangulation + particle filter + dead reckoning
- Validates position against observation reality to detect drift
- Manages breadcrumb trail for navigation fallback

**NavigationManager**
- Path planning and obstacle avoidance
- Context-aware navigation (search mode vs. normal navigation)
- Oscillation detection and recovery

**MapManager**
- Builds and maintains spatial map of the environment
- Tracks walls, free cells, stations, and extractors
- Incremental updates from observations

**ObjectDiscovery**
- Discovers extractors, stations, and recipes from observations
- Position drift detection via conflicting landmark observations
- Recipe learning from assembler protocol outputs

**ResourceManager**
- Prioritizes resource collection based on recipe requirements
- Extractor selection and claiming for multi-agent coordination
- Handles extractor cooldowns and depletion

**TeamCoordinator**
- Multi-agent resource claiming to prevent conflicts
- Craft queue management for assembler access
- Collision avoidance with teammates

**RecoveryController**
- Unified recovery system for stuck states
- Evidence-based state machine (NOMINAL → CONCERN → ALERT → CRITICAL)
- Escalating recovery strategies

**DeadEndEscapeManager**
- Detects dead-end corridors and trapped states
- Backtracking and alternative route finding
- Map healing to fix false wall traps

**ExplorationManager**
- Frontier-based exploration for unknown areas
- Balances exploration with exploitation
- Directional persistence to avoid oscillation

## Key Algorithms

### Position Tracking (Hybrid Approach)

```
1. Triangulation (ground truth when available)
   - Use visible landmarks (stations/extractors) with known positions
   - Solve for agent position via distance constraints
   - High confidence when successful

2. Particle Filter (probabilistic)
   - Predict: propagate particles based on motion model
   - Update: reweight particles based on landmark observations
   - Resample: eliminate low-weight particles
   - Provides position estimate + uncertainty

3. Dead Reckoning (fallback)
   - Track movement delta from last action
   - Accumulates drift over time
   - Used only when other methods fail
```

### Phase State Machine

```
GATHER:
  - Collect needed resources from extractors
  - Explore if missing resource types
  - Transition to ASSEMBLE when all resources collected

ASSEMBLE:
  - Navigate to assembler
  - Wait in queue if teammates are crafting
  - Move into assembler to trigger crafting
  - Transition to DELIVER when heart crafted

DELIVER:
  - Navigate to chest
  - Move into/adjacent to chest to deposit
  - Transition to GATHER if more hearts needed

RECHARGE:
  - Navigate to charger when energy low
  - Stay at charger until energy threshold reached
  - Transition back to appropriate phase
```

### Token Parsing Optimization

The policy parses observation tokens **once per step** into indexed structures:

```python
ParsedTokens:
  - position_index: dict[(row, col)] → list[TokenInfo]  # O(1) lookup
  - walls, chargers, assemblers, chests: list[TokenInfo]  # Pre-categorized
  - agents, extractors by type: list[TokenInfo]
```

This eliminates 25+ redundant iterations over observation tokens per step.

### Recovery System

Multi-level recovery based on evidence accumulation:

```
NOMINAL: Normal operation
  ↓ (failed moves, oscillation, position uncertainty)
CONCERN: Minor issues detected
  ↓ (accumulating evidence)
ALERT: Clear problem, try recovery
  ↓ (severe stuck state)
CRITICAL: Desperate measures
  - Clear local map
  - Force exploration
  - Random walk
```

## Performance Characteristics

**Computational Complexity:**
- Token parsing: O(k) where k = observation window size (~121 cells)
- Map updates: O(k) incremental sync
- Pathfinding: O(n²) worst case, cached for repeated queries
- Position tracking: O(p) where p = particle count (default 100)

**Scalability:**
- Map size: Handles 500×500 grids efficiently
- Multi-agent: Tested with 2-8 agents
- Mission complexity: Adapts to various resource requirements

## Usage

### Training

```bash
uv run ./tools/run.py train arena run=harvest_experiment trainer.total_timesteps=100000
```

### Evaluation

```bash
uv run ./tools/run.py evaluate arena policy_uri=harvest
```

### Configuration

Key parameters in `HarvestState`:
- `recharge_low/high`: Energy thresholds for recharge phase
- `heart_recipe`: Resource requirements (auto-discovered from environment)
- `map_size`: Initialized to 500×500, adapts to actual map

## Design Principles

1. **Modularity**: Each manager handles one concern with clear interfaces
2. **Statelessness**: Managers are stateless; all state lives in `HarvestState`
3. **Determinism**: Seeded RNG ensures reproducible behavior
4. **Observation-driven**: Always trust observations over beliefs
5. **Graceful degradation**: Multiple fallback strategies for robustness

## Debugging

Enable verbose logging:
```python
self._verbose = True  # in HarvestAgentPolicy.__init__
```

Logs are written to `harvest_detailed.log` with:
- Position tracking (triangulation, particle filter, drift)
- Phase transitions and decision points
- Navigation failures and recovery attempts
- Resource claiming and extractor usage

## Common Issues

**High move failure rate (>5%):**
- Check observation validation is enabled
- Verify map updates are running every step
- Inspect position confidence (belief_conf should be >0.5)

**Agent stuck in oscillation:**
- Oscillation detector triggers recovery after 3 loops
- Check forced exploration direction is applied
- Verify pathfinding is cleared on detection

**Resource gathering incomplete:**
- Ensure heart recipe is discovered (check logs)
- Verify extractors are found for all resource types
- Check extractor claiming logic (multi-agent)

**Craft queue deadlock:**
- Agents wait max 20 steps before exploring
- Queue position is recalculated each step
- Agents release claims if blocked for 30+ steps

## Code Structure

```
harvest/
├── harvest_policy.py          # Main policy class
├── phase_executor.py          # Phase execution logic
├── phase_manager.py           # Phase selection logic
├── position_tracker.py        # Position estimation
├── navigation.py              # Path planning
├── map.py                     # Spatial mapping
├── object_discovery.py        # Object/recipe discovery
├── resources.py               # Resource management
├── team_coordinator.py        # Multi-agent coordination
├── recovery_unified.py        # Recovery system
├── exploration.py             # Exploration strategy
├── deadend_escape.py          # Dead-end handling
├── state.py                   # State definitions
├── types.py                   # Data types
├── constants.py               # Configuration constants
└── utils.py                   # Helper functions
```

## Contributing

When modifying the harvest policy:
1. Maintain separation of concerns (use managers, not monolithic code)
2. Keep state in `HarvestState`, managers stateless
3. Add logging for new decision points
4. Run type checking: `uv run ty check harvest/`
5. Format code: `uv run ruff format harvest/`
6. Test on multiple map sizes and agent counts

## License

See repository root for license information.
