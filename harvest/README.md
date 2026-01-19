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

## Agent Capabilities: The 11×11 Observation Window

**CRITICAL UNDERSTANDING**: The agent has **perfect local vision** through an 11×11 observation window centered on its current position.

### What The Agent Can See

```
Observation Grid (11×11):
- Agent is always at center: (obs_row=5, obs_col=5)
- Vision extends 5 cells in each direction (N/S/E/W)
- Total observable area: 121 cells
- Updates EVERY SINGLE STEP with ground truth
```

**Observable entities:**
- Walls (impassable terrain)
- Other agents (collision risk)
- Extractors (carbon, oxygen, germanium, silicon)
- Stations (assembler, chest, charger)
- Empty cells (safe to traverse)

**Code reference** (`harvest_policy.py:96-98`):
```python
self._obs_hr = policy_env_info.obs_height // 2  # = 5
self._obs_wr = policy_env_info.obs_width // 2   # = 5
# Agent sees from (row-5, col-5) to (row+5, col+5)
```

### Critical Implications for Policy Design

**1. Wall Collisions Should Be IMPOSSIBLE**
- Agent can see walls up to 5 cells away
- Moving into an adjacent wall means we ignored the observation
- **Expected wall collision rate: 0%** (we have perfect adjacent vision)

**2. The Observation Window is Ground Truth**
- World coordinates can drift (triangulation errors, particle filter uncertainty)
- The 11×11 window is ALWAYS accurate (it's what's actually around the agent)
- **Observation should be PRIMARY, world coordinates SECONDARY**

**3. Observation-First Movement Architecture**
The correct architecture is:
```
EVERY STEP:
1. Check observation for adjacent cells (4 directions)
2. Build safe_directions = {north: bool, south: bool, east: bool, west: bool}
3. Filter movement options by safe_directions FIRST
4. THEN decide which safe direction best achieves our goal
5. NEVER attempt moves that aren't in safe_directions
```

**4. Noop Should Be Rare**
The agent should noop ONLY when:
- Intentionally waiting at extractor (on cooldown)
- Intentionally using a station (assembler/chest/charger)
- **NOT because "all directions blocked"** - that indicates a bug

### Historical Architecture Problem (Now Fixed)

**Old (Broken) Architecture:**
```
1. Complex pathfinding using world coordinates
2. Blind navigation toward believed positions
3. Generate move action
4. THEN validate against observation (reactive)
5. If blocked, return noop or try alternate
→ Result: Thousands of noops, 40%+ move failures
```

**Why it failed:**
- World coordinates can be wrong (position drift)
- Pathfinding uses stale map data
- Validation is reactive, not proactive
- Agent walks into visible walls because validation is too late

**New (Fixed) Architecture:**
```
1. Check observation for adjacent safety FIRST
2. Get safe_directions from ground truth
3. Filter ALL navigation options by safe_directions
4. Pick best safe direction for current goal
5. Move (guaranteed to succeed if observation correct)
→ Result: 0% wall collisions, always making progress
```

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

## Contributing

When modifying the harvest policy:
1. Maintain separation of concerns (use managers, not monolithic code)
2. Keep state in `HarvestState`, managers stateless
3. Add logging for new decision points
4. Run type checking: `uv run ty check harvest/`
5. Format code: `uv run ruff format harvest/`
6. Test on multiple map sizes and agent counts

## How I might write a new policy

1. Every step, get all the game data the agent. Walls, extractors, assembler, chest, agents. Positions, resources, vibes.
2. Frontier exploration. This is good.
3. Build a map in memory for the agent from observation as you explore.
4. Pathfinding. Djikstra's using the in-memory map you're building from observation. Navigation to extractors and back to the assembler when you're ready and around walls.
4. Logic to use extractors. Finding them, keeping track of them, using them, their cooldowns, avoiding ones on cooldown and navigating away, avoiding conflict with others.
5. Recharge strategy. This is good. Exploring and getting resources and managing charge is crucial.
6. Vibe strategy. This is needed for multiplayer coordination and crucial to craft hearts.
7. Logic to use the assembler. Navigation back to the assembler who's location we remember and the usage of.
