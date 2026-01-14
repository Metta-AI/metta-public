---
Comprehensive Analysis: Harvest Policy Refactoring & Upgrade

★ Insight ─────────────────────────────────────
The harvest policy represents a fascinating case study in emergent complexity management. What started as a simple state machine has evolved into ~12,000 lines across specialized managers - yet fundamental issues persist. This is a classic example of how local optimizations (fixing Training Facility) can create global brittleness (failing on Hello World).
─────────────────────────────────────────────────

---
Current Architecture Summary

What exists:
- Layered orchestration: HarvestPolicy → HarvestAgentPolicy → Phase Executor → Managers
- State management: NavigationStateManager and DiscoveryStateManager (recently introduced)
- Multi-layer position tracking: Triangulation → Particle Filter → Dead Reckoning
- Recovery cascade: OscillationDetector → NavigationRecoveryManager → DeadEndEscapeManager

Performance reality:
┌───────────────────┬──────────────┬────────────────┐
│      Mission      │ Success Rate │ Hearts/Episode │
├───────────────────┼──────────────┼────────────────┤
│ Training Facility │ 100%         │ 1.7 avg        │
├───────────────────┼──────────────┼────────────────┤
│ TF Easy           │ 100%         │ 3.3 avg        │
├───────────────────┼──────────────┼────────────────┤
│ Hello World       │ 0%           │ 0              │
├───────────────────┼──────────────┼────────────────┤
│ Machina 1         │ 33%          │ 0.7 avg        │
└───────────────────┴──────────────┴────────────────┘
---
Core Problems Identified

1. Position Drift Catastrophe

# Currently DISABLED due to feedback loops:
# self.position_tracker.update_position_from_observation(state, obs, ...)
- Triangulation jumps aggressively, corrupting map state
- Map objects get moved to match drifted agent position (death spiral)
- Healing is reactive (after stuck) rather than preventive

2. Recovery System Fragmentation

- 4 separate systems: OscillationDetector, NavigationRecoveryManager, DeadEndEscapeManager, Phase timeouts
- 150+ step cascades before resolution
- No unified "belief state" about why navigation failed

3. Mission Overfitting

- Hardcoded assumptions about map structure (corner extractors, central assembly)
- Works on 13×13 Training Facility, fails on 100×100 procedural Hello World
- No adaptation to diverse mission variants (32+ variants, 10 difficulty levels exist!)

---
Recommendations: Architecture Upgrades

● Recommendation 1: Belief State Architecture (Theoretical Pattern)

Replace scattered state tracking with a unified Belief State that represents the agent's probabilistic understanding of the world:

@dataclass
class BeliefState:
    """Probabilistic world model with confidence levels"""

    # Position belief (replaces multi-layer tracking)
    position: PositionBelief  # Gaussian distribution, not point estimate

    # Map belief (replaces occupancy grid)
    map_cells: dict[Position, CellBelief]  # P(cell_type | observations)

    # Object beliefs (replaces hardcoded station locations)
    stations: dict[StationType, ObjectBelief]  # P(location, exists, operational)
    extractors: list[ExtractorBelief]  # With confidence, cooldown estimates

    # Self-model
    energy_belief: Distribution  # Handles observation noise
    inventory_belief: InventoryBelief

@dataclass  
class PositionBelief:
    mean: Position
    covariance: np.ndarray  # 2x2 uncertainty
    confidence: float  # 0-1, when to trust

    def should_trust(self, threshold: float = 0.8) -> bool:
        return self.confidence >= threshold

★ Insight ─────────────────────────────────────
Belief States come from robotics (SLAM, probabilistic robotics) and solve exactly the harvest policy's core problem: when to trust observations. Rather than boolean flags like position_stable, we track continuous confidence that naturally decays and updates. This is a theoretically principled solution to the position drift problem.
─────────────────────────────────────────────────

---
Recommendation 2: Hierarchical Task Network (HTN) Planner

Replace the phase state machine with a goal-oriented HTN architecture:

class HarvestHTN:
    """Hierarchical Task Network for harvest missions"""

    def plan(self, belief: BeliefState, goal: Goal) -> TaskPlan:
        """Decompose high-level goal into primitive actions"""

        if isinstance(goal, DeliverHeartsGoal):
            return self.plan_deliver_hearts(belief, goal.count)
        elif isinstance(goal, GatherResourceGoal):
            return self.plan_gather(belief, goal.resource, goal.amount)
        # ... etc

    def plan_deliver_hearts(self, belief: BeliefState, count: int) -> TaskPlan:
        """Decompose heart delivery into subtasks"""
        tasks = []

        # Calculate resource needs
        recipe = belief.discovered_recipe or DEFAULT_RECIPE
        needed = self.calculate_deficit(belief.inventory_belief, recipe, count)

        # Plan gathering for each deficit
        for resource, amount in needed.items():
            if amount > 0:
                tasks.append(GatherResourceGoal(resource, amount))

        # Plan assembly
        tasks.append(AssembleHeartsGoal(count))

        # Plan delivery
        tasks.append(DepositHeartsGoal(count))

        return TaskPlan(tasks, priority="sequential")

Benefits:
- Goal reasoning: Understands why it's doing actions, can re-plan when stuck
- Composable: Missions become goal configurations, not code changes
- Interruptible: Can pause current subtask for energy recharge, then resume

---
Recommendation 3: Unified Recovery Controller

Consolidate fragmented recovery into a single state machine:

class RecoveryController:
    """Unified stuck detection and recovery"""

    class RecoveryState(Enum):
        NOMINAL = "nominal"
        DETECTING = "detecting"
        LIGHT_RECOVERY = "light"
        PATH_REPLANNING = "replan"
        EXPLORATION = "explore"
        RANDOM_WALK = "random"
        MAP_HEALING = "healing"

    def __init__(self):
        self.state = RecoveryState.NOMINAL
        self.stuck_evidence = StuckEvidence()

    def update(self, belief: BeliefState, last_action_result: ActionResult) -> RecoveryAction:
        """Single entry point for all recovery logic"""

        # Accumulate evidence
        self.stuck_evidence.update(
            position_changed=last_action_result.position_changed,
            action_succeeded=last_action_result.succeeded,
            oscillation_score=self._detect_oscillation(belief),
            dead_end_score=self._detect_dead_end(belief),
        )

        # State transitions based on evidence
        if self.stuck_evidence.confidence > 0.9:
            self._escalate()
        elif self.stuck_evidence.confidence < 0.1:
            self.state = RecoveryState.NOMINAL

        return self._get_recovery_action()

    def _escalate(self):
        """Escalation ladder: nominal → detecting → light → replan → explore → random → healing"""
        transitions = {
            RecoveryState.NOMINAL: RecoveryState.DETECTING,
            RecoveryState.DETECTING: RecoveryState.LIGHT_RECOVERY,
            RecoveryState.LIGHT_RECOVERY: RecoveryState.PATH_REPLANNING,
            RecoveryState.PATH_REPLANNING: RecoveryState.EXPLORATION,
            RecoveryState.EXPLORATION: RecoveryState.RANDOM_WALK,
            RecoveryState.RANDOM_WALK: RecoveryState.MAP_HEALING,
        }
        self.state = transitions.get(self.state, RecoveryState.MAP_HEALING)

★ Insight ─────────────────────────────────────
The current recovery system has implicit state scattered across 4 managers. This refactoring makes recovery state explicit with clear escalation rules. The StuckEvidence accumulator follows the evidence accumulator pattern from cognitive science - we don't flip states on single observations but accumulate evidence until confidence crosses thresholds.
─────────────────────────────────────────────────

---
Recommendation 4: Mission Adaptation Layer

Add runtime adaptation to diverse mission configurations:

class MissionAdapter:
    """Adapts policy behavior to mission characteristics"""

    def __init__(self):
        self.profile = None

    def profile_mission(self, initial_obs: AgentObservation, env_info: PolicyEnvInterface) -> MissionProfile:
        """Infer mission characteristics from first observation"""

        profile = MissionProfile()

        # Infer map characteristics
        profile.map_scale = self._estimate_map_scale(initial_obs)
        profile.resource_density = self._estimate_density(initial_obs)

        # Infer from assembler protocols (available in env_info!)
        profile.heart_recipe = self._extract_recipe(env_info.assembler_protocols)
        profile.supports_vibe_assembly = self._check_vibe_protocols(env_info)
        profile.has_clipping = self._check_unclip_protocols(env_info)

        # Adapt thresholds
        profile.energy_thresholds = self._compute_energy_thresholds(profile)
        profile.exploration_budget = self._compute_exploration_budget(profile)

        return profile

    def _compute_energy_thresholds(self, profile: MissionProfile) -> EnergyThresholds:
        """Dynamic thresholds based on map scale"""
        if profile.map_scale == MapScale.SMALL:
            return EnergyThresholds(low=20, high=50, critical=10)
        elif profile.map_scale == MapScale.LARGE:
            return EnergyThresholds(low=60, high=90, critical=20)
        # ...

Key insight: The PolicyEnvInterface already provides assembler_protocols - use this to dynamically discover recipes rather than hardcoding!

---
Recommendation 5: Vibe-Based Team Coordination Protocol

Leverage the mettagrid vibe system for emergent coordination:

class TeamCoordinationProtocol:
    """Emergent multi-agent coordination via vibes"""

    # Vibe vocabulary (matches cogames assembler protocols)
    VIBES = {
        "gathering_carbon": "carbon_a",
        "gathering_oxygen": "oxygen_a",
        "gathering_germanium": "germanium_a",
        "gathering_silicon": "silicon_a",
        "ready_to_assemble": "heart_a",
        "delivering": "heart_b",
        "need_energy": "charger",
        "crafting_gear": "gear",
    }

    def broadcast_intent(self, current_task: Task) -> str:
        """Convert current task to vibe for teammates to observe"""
        if isinstance(current_task, GatherResourceGoal):
            return self.VIBES[f"gathering_{current_task.resource}"]
        elif isinstance(current_task, AssembleHeartsGoal):
            return self.VIBES["ready_to_assemble"]
        # ...

    def infer_teammate_intent(self, teammate_vibe: str) -> Optional[Task]:
        """Decode teammate's vibe into their likely task"""
        reverse_map = {v: k for k, v in self.VIBES.items()}
        return reverse_map.get(teammate_vibe)

    def coordinate_resource_allocation(
        self, 
        my_intent: Task,
        teammate_intents: list[Task],
        available_extractors: list[ExtractorBelief]
    ) -> Task:
        """Avoid conflicts by choosing uncontested resources"""
        # If teammate is gathering carbon, I gather oxygen
        contested = {t.resource for t in teammate_intents if isinstance(t, GatherResourceGoal)}
        for resource in ["carbon", "oxygen", "germanium", "silicon"]:
            if resource not in contested:
                return GatherResourceGoal(resource, self._calculate_need(resource))

★ Insight ─────────────────────────────────────
This is emergent coordination - there's no central controller, no explicit messages. Agents observe each other's vibes and implicitly coordinate. This matches how the cogames assembler protocols work: multiple agents with the right vibes trigger cooperative recipes. The vibe system is underutilized in the current harvest policy!
─────────────────────────────────────────────────

---

● Theoretical Programming Patterns

Pattern 1: Observation-Belief-Decision-Action (OBDA) Loop

Replace the current step function with a principled decision loop:

class HarvestAgent:
    """OBDA architecture for principled agent design"""

    def step(self, obs: AgentObservation, state: HarvestState) -> Tuple[Action, HarvestState]:
        # 1. OBSERVATION → Update beliefs from new observation
        state.belief = self.belief_updater.update(state.belief, obs)

        # 2. BELIEF → Check for anomalies, trigger recovery if needed
        if self.recovery_controller.should_intervene(state.belief):
            action = self.recovery_controller.get_recovery_action(state.belief)
            return action, state

        # 3. DECISION → Plan or continue current plan
        if state.current_plan is None or state.current_plan.invalidated_by(state.belief):
            state.current_plan = self.planner.plan(state.belief, self.mission_goal)

        # 4. ACTION → Execute next action from plan
        action = state.current_plan.next_action(state.belief)

        return action, state

Why this matters: Clear separation of concerns. Each component can be tested independently. Debugging is tractable.

---
Pattern 2: Lazy Evaluation with Memoization

For expensive computations (pathfinding, frontier exploration):

class LazyPathfinder:
    """Lazy pathfinding with intelligent cache invalidation"""

    def __init__(self):
        self._cache: dict[tuple[Position, Position], CachedPath] = {}

    def path_to(self, belief: BeliefState, target: Position) -> list[Position]:
        """Returns cached path if still valid, else recomputes"""
        cache_key = (belief.position.mean.as_tuple(), target.as_tuple())

        cached = self._cache.get(cache_key)
        if cached and cached.still_valid(belief):
            return cached.path

        # Expensive computation - only when needed
        new_path = self._compute_astar(belief.map_cells, belief.position.mean, target)
        self._cache[cache_key] = CachedPath(
            path=new_path,
            computed_at=belief.step_count,
            map_hash=belief.map_hash,  # Invalidate if map changes
        )
        return new_path

    def invalidate_near(self, position: Position, radius: int = 5):
        """Selective invalidation when map changes locally"""
        to_remove = [
            key for key in self._cache
            if self._within_radius(key, position, radius)
        ]
        for key in to_remove:
            del self._cache[key]

---
Pattern 3: Finite State Transducer (FST) for Phase Logic

Replace imperative phase logic with declarative state machine:

from dataclasses import dataclass
from typing import Callable

@dataclass
class Transition:
    from_state: str
    to_state: str
    guard: Callable[[BeliefState], bool]
    action: Callable[[BeliefState], None]

class PhaseTransducer:
    """Declarative phase management"""

    transitions = [
        Transition("gather", "recharge",
                    guard=lambda b: b.energy_belief.mean < 20,
                    action=lambda b: None),
        Transition("gather", "assemble",
                    guard=lambda b: b.has_resources_for_heart(),
                    action=lambda b: None),
        Transition("assemble", "deliver",
                    guard=lambda b: b.inventory_belief.hearts > 0,
                    action=lambda b: None),
        Transition("deliver", "gather",
                    guard=lambda b: b.inventory_belief.hearts == 0,
                    action=lambda b: None),
        Transition("recharge", "gather",
                    guard=lambda b: b.energy_belief.mean > 60,
                    action=lambda b: None),
        # Recovery transitions
        Transition("*", "recovery",
                    guard=lambda b: b.stuck_evidence.confidence > 0.9,
                    action=lambda b: None),
    ]

    def next_phase(self, current: str, belief: BeliefState) -> str:
        """Find first valid transition"""
        for t in self.transitions:
            if (t.from_state == current or t.from_state == "*") and t.guard(belief):
                t.action(belief)
                return t.to_state
        return current

★ Insight ─────────────────────────────────────
Finite State Transducers make phase logic auditable and testable. Each transition is a pure function you can unit test. The current harvest policy has phase transitions buried in 100+ lines of nested conditionals - this pattern makes them declarative and visible.
─────────────────────────────────────────────────

---
Pattern 4: Observation Streaming with Windowed Aggregation

For robust feature extraction over time:

class ObservationStream:
    """Windowed observation processing for robust feature extraction"""

    def __init__(self, window_size: int = 10):
        self.window = deque(maxlen=window_size)

    def add(self, obs: AgentObservation):
        self.window.append(obs)

    def stable_position(self) -> Optional[Position]:
        """Return position only if stable over window"""
        positions = [self._extract_position(o) for o in self.window]
        if len(set(positions)) == 1:
            return positions[0]
        return None

    def object_consensus(self, object_type: str) -> dict[Position, float]:
        """Probabilistic object locations from repeated observations"""
        counts: dict[Position, int] = defaultdict(int)
        for obs in self.window:
            for pos in self._find_objects(obs, object_type):
                counts[pos] += 1
        return {pos: count / len(self.window) for pos, count in counts.items()}

---

● Concrete Code Organization

Proposed Directory Structure

harvest/
├── __init__.py
├── harvest_policy.py          # Thin orchestrator (< 200 lines)
│
├── belief/                    # Belief state management
│   ├── __init__.py
│   ├── belief_state.py        # Core BeliefState dataclass
│   ├── belief_updater.py      # Observation → Belief updates
│   ├── position_belief.py     # Gaussian position tracking
│   └── map_belief.py          # Probabilistic map representation
│
├── planning/                  # Goal-oriented planning
│   ├── __init__.py
│   ├── goals.py               # Goal hierarchy (GatherGoal, AssembleGoal, etc.)
│   ├── htn_planner.py         # Hierarchical task network
│   ├── task_plan.py           # Executable task sequences
│   └── pathfinding.py         # A* with lazy caching
│
├── execution/                 # Action execution
│   ├── __init__.py
│   ├── phase_executor.py      # Phase-specific action selection
│   ├── phase_transducer.py    # Declarative phase transitions
│   └── action_primitives.py   # Low-level action helpers
│
├── recovery/                  # Unified recovery system
│   ├── __init__.py
│   ├── recovery_controller.py # Single recovery state machine
│   ├── stuck_evidence.py      # Evidence accumulator
│   └── recovery_actions.py    # Recovery action library
│
├── coordination/              # Multi-agent coordination
│   ├── __init__.py
│   ├── vibe_protocol.py       # Vibe-based communication
│   ├── team_coordinator.py    # Resource claim management
│   └── intent_inference.py    # Infer teammate goals
│
├── adaptation/                # Mission adaptation
│   ├── __init__.py
│   ├── mission_adapter.py     # Runtime mission profiling
│   ├── mission_profile.py     # Profile dataclass
│   └── threshold_calculator.py # Dynamic threshold computation
│
├── observation/               # Observation processing
│   ├── __init__.py
│   ├── parser.py              # Token → structured data
│   ├── stream.py              # Windowed aggregation
│   └── feature_extractor.py   # High-level features
│
├── state/                     # State management (keep existing)
│   ├── __init__.py
│   ├── harvest_state.py       # Main state dataclass
│   ├── navigation_state.py    # Navigation sub-state
│   └── discovery_state.py     # Discovery sub-state
│
└── constants.py               # All thresholds and magic numbers

Key Interface Definitions

# harvest/harvest_policy.py - Thin orchestrator

class HarvestAgentPolicy(StatefulPolicyImpl[HarvestState]):
    """Main policy - orchestrates components, < 200 lines"""

    def __init__(self, policy_env_info: PolicyEnvInterface, agent_id: int):
        # Initialize all components
        self.belief_updater = BeliefUpdater()
        self.planner = HTNPlanner()
        self.phase_transducer = PhaseTransducer()
        self.recovery_controller = RecoveryController()
        self.mission_adapter = MissionAdapter()
        self.team_coordinator = TeamCoordinator()
        self.observation_parser = ObservationParser(policy_env_info)

        self._actions = policy_env_info.actions
        self._agent_id = agent_id

    def initial_agent_state(self) -> HarvestState:
        return HarvestState(agent_id=self._agent_id)

    def step_with_state(
        self, obs: AgentObservation, state: HarvestState
    ) -> Tuple[Action, HarvestState]:

        state.step_count += 1

        # First step: profile mission
        if state.step_count == 1:
            state.mission_profile = self.mission_adapter.profile_mission(
                obs, self._policy_env_info
            )

        # OBDA loop
        parsed = self.observation_parser.parse(obs)
        state.belief = self.belief_updater.update(state.belief, parsed)

        # Recovery check
        if self.recovery_controller.should_intervene(state.belief):
            action = self.recovery_controller.get_action(state)
            return self._execute(action, state)

        # Phase transition
        state.phase = self.phase_transducer.next_phase(state.phase, state.belief)

        # Plan if needed
        if state.plan is None or state.plan.needs_replan(state.belief):
            state.plan = self.planner.plan(state.belief, state.phase)

        # Execute
        action = state.plan.next_action(state.belief)
        return self._execute(action, state)

---

● Phased Implementation Roadmap

Phase 1: Foundation Stabilization

Goal: Fix position drift without breaking what works
┌──────┬─────────────────────────────────────────────────────────────────────────┐
│ Task │                               Description                               │
├──────┼─────────────────────────────────────────────────────────────────────────┤
│ 1.1  │ Extract BeliefState dataclass with PositionBelief (Gaussian, not point) │
├──────┼─────────────────────────────────────────────────────────────────────────┤
│ 1.2  │ Implement BeliefUpdater with conservative position updates              │
├──────┼─────────────────────────────────────────────────────────────────────────┤
│ 1.3  │ Add confidence thresholds before map mutations                          │
├──────┼─────────────────────────────────────────────────────────────────────────┤
│ 1.4  │ Keep existing phase logic but route through new belief layer            │
└──────┴─────────────────────────────────────────────────────────────────────────┘
Success metric: Training Facility stays 100%, no regressions

---
Phase 2: Unified Recovery

Goal: Consolidate 4 recovery systems into 1
┌──────┬───────────────────────────────────────────────────────────┐
│ Task │                        Description                        │
├──────┼───────────────────────────────────────────────────────────┤
│ 2.1  │ Implement StuckEvidence accumulator                       │
├──────┼───────────────────────────────────────────────────────────┤
│ 2.2  │ Build RecoveryController state machine                    │
├──────┼───────────────────────────────────────────────────────────┤
│ 2.3  │ Migrate oscillation detection into evidence               │
├──────┼───────────────────────────────────────────────────────────┤
│ 2.4  │ Migrate dead-end detection into evidence                  │
├──────┼───────────────────────────────────────────────────────────┤
│ 2.5  │ Remove old recovery managers, point to unified controller │
└──────┴───────────────────────────────────────────────────────────┘
Success metric: Same or better recovery with cleaner code

---
Phase 3: Mission Adaptation

Goal: Handle diverse missions without hardcoding
┌──────┬────────────────────────────────────────────────────────┐
│ Task │                      Description                       │
├──────┼────────────────────────────────────────────────────────┤
│ 3.1  │ Build MissionAdapter with runtime profiling            │
├──────┼────────────────────────────────────────────────────────┤
│ 3.2  │ Extract heart recipe from env_info.assembler_protocols │
├──────┼────────────────────────────────────────────────────────┤
│ 3.3  │ Implement dynamic threshold calculation                │
├──────┼────────────────────────────────────────────────────────┤
│ 3.4  │ Add exploration budget scaling for large maps          │
└──────┴────────────────────────────────────────────────────────┘
Success metric: >50% success on Hello World (currently 0%)

---
Phase 4: Planning Architecture

Goal: Replace state machine with goal reasoning
┌──────┬─────────────────────────────────────────────────────────────┐
│ Task │                         Description                         │
├──────┼─────────────────────────────────────────────────────────────┤
│ 4.1  │ Define Goal hierarchy (Gather, Assemble, Deliver, Recharge) │
├──────┼─────────────────────────────────────────────────────────────┤
│ 4.2  │ Implement HTNPlanner for goal decomposition                 │
├──────┼─────────────────────────────────────────────────────────────┤
│ 4.3  │ Build PhaseTransducer for declarative transitions           │
├──────┼─────────────────────────────────────────────────────────────┤
│ 4.4  │ Integrate planner into OBDA loop                            │
└──────┴─────────────────────────────────────────────────────────────┘
Success metric: Code is testable, behavior unchanged

---
Phase 5: Team Coordination

Goal: Emergent multi-agent coordination via vibes
┌──────┬───────────────────────────────────────────────────────────┐
│ Task │                        Description                        │
├──────┼───────────────────────────────────────────────────────────┤
│ 5.1  │ Implement VibeProtocol for intent broadcasting            │
├──────┼───────────────────────────────────────────────────────────┤
│ 5.2  │ Add teammate intent inference from observations           │
├──────┼───────────────────────────────────────────────────────────┤
│ 5.3  │ Build resource deconfliction (avoid contested extractors) │
├──────┼───────────────────────────────────────────────────────────┤
│ 5.4  │ Test on 4-agent scenarios                                 │
└──────┴───────────────────────────────────────────────────────────┘
Success metric: Multi-agent episodes show coordination (no collisions at extractors)

---
Phase 6: Advanced Features

Goal: Handle complex mission variants
┌──────┬─────────────────────────────────────────────┐
│ Task │                 Description                 │
├──────┼─────────────────────────────────────────────┤
│ 6.1  │ Add clipping detection and unclip planning  │
├──────┼─────────────────────────────────────────────┤
│ 6.2  │ Implement gear crafting for repair missions │
├──────┼─────────────────────────────────────────────┤
│ 6.3  │ Support vibe-check assembly protocols       │
├──────┼─────────────────────────────────────────────┤
│ 6.4  │ Handle resource scarcity variants           │
└──────┴─────────────────────────────────────────────┘
Success metric: >75% success across diagnostic mission suite

---

● Summary: Key Innovations
┌────────────────────────┬──────────────────────────────────────────────┬──────────────────────────────────────────┐
│        Problem         │               Current Approach               │           Recommended Solution           │
├────────────────────────┼──────────────────────────────────────────────┼──────────────────────────────────────────┤
│ Position drift         │ Multi-layer tracking, disabled triangulation │ Belief State with confidence thresholds  │
├────────────────────────┼──────────────────────────────────────────────┼──────────────────────────────────────────┤
│ Recovery fragmentation │ 4 overlapping systems                        │ Unified RecoveryController state machine │
├────────────────────────┼──────────────────────────────────────────────┼──────────────────────────────────────────┤
│ Mission overfitting    │ Hardcoded Training Facility assumptions      │ MissionAdapter with runtime profiling    │
├────────────────────────┼──────────────────────────────────────────────┼──────────────────────────────────────────┤
│ Phase complexity       │ 1000+ line conditionals                      │ PhaseTransducer declarative FST          │
├────────────────────────┼──────────────────────────────────────────────┼──────────────────────────────────────────┤
│ Team coordination      │ Basic resource claims                        │ VibeProtocol emergent coordination       │
└────────────────────────┴──────────────────────────────────────────────┴──────────────────────────────────────────┘
---
Creative/Novel Ideas for Future Exploration

1. Monte Carlo Tree Search (MCTS) for Long-Horizon Planning: Rather than greedy phase selection, simulate multiple futures to choose optimal action sequences
2. Self-Play Curriculum: Train harvest agents against each other with shared resources to discover robust coordination strategies
3. Meta-Learning Adaptation: Learn a "fast adaptation" module that quickly profiles new missions from first 100 steps
4. Attention-Based Observation: Replace token parsing with learned attention over observation tokens - let the model decide what's important
5. Neuro-Symbolic Hybrid: Keep the symbolic planning (HTN) but learn the heuristics (which extractor to visit) with small networks
6. Inverse Reinforcement Learning: Learn reward function from successful harvest episodes to better understand what "good behavior" looks like

---
★ Insight ─────────────────────────────────────
The harvest policy is at an interesting inflection point. The recent StateManager refactoring shows good engineering instincts, but the fundamental issues are architectural, not implementational. The shift from procedural state machine to belief-state + planning represents a paradigm change that will enable:
- Principled handling of uncertainty (position drift)
- Goal-oriented reasoning (why am I doing this?)
- Emergent coordination (vibes as implicit communication)
- Mission generalization (adapting to 32+ variants)

This is essentially moving from "reactive agent" to "deliberative agent" - a well-studied transition in agent architectures.
─────────────────────────────────────────────────
