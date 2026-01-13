"""Team coordination for multi-agent harvest missions.

Tracks teammates, their intentions, capabilities, and coordinates collaborative
heart crafting. The goal: be a good teammate!
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .state import HarvestState
    from .types import ExtractorInfo


class TeamRole(Enum):
    """Roles agents can take in the team."""

    GATHERER_CARBON = "gatherer:carbon"
    GATHERER_OXYGEN = "gatherer:oxygen"
    GATHERER_GERMANIUM = "gatherer:germanium"
    GATHERER_SILICON = "gatherer:silicon"
    CRAFTER = "crafter"  # Has resources, heading to assembler
    DELIVERER = "deliverer"  # Has hearts, heading to chest
    EXPLORER = "explorer"  # Searching for stations/resources
    RECHARGER = "recharger"  # Low energy, heading to charger


class TeamState(Enum):
    """Team coordination state machine."""

    SOLO = "solo"  # No teammates visible
    COORDINATING = "coordinating"  # Negotiating roles
    LEADER = "leader"  # Directing team strategy
    FOLLOWER = "follower"  # Following team strategy


@dataclass
class TeammateState:
    """Complete state tracking for a single teammate.

    Tracks position, movement, vibe (intent), inventory (capability),
    and inferred role to enable effective coordination.
    """

    agent_id: int

    # Position tracking
    last_seen_step: int
    last_seen_position: tuple[int, int]
    position_history: list[tuple[int, int]] = field(
        default_factory=list
    )  # Last 10 positions

    # Movement analysis
    heading_direction: Optional[str] = None  # Inferred from position history
    velocity: float = 0.0  # Cells per step
    is_stationary: bool = False

    # Intent/capability tracking
    last_seen_vibe: str = "default"
    last_seen_inventory: dict[str, int] = field(default_factory=dict)  # C, O, Ge, Si, H
    last_seen_energy: Optional[int] = None

    # Role inference
    inferred_role: Optional[TeamRole] = None
    role_confidence: float = 0.0  # 0.0 to 1.0

    # Interaction tracking
    times_seen: int = 0
    last_near_extractor: Optional[tuple[int, int]] = (
        None  # Which extractor they're near
    )
    last_near_station: Optional[str] = None  # "assembler", "chest", "charger"

    # Coordination state
    is_frozen: bool = False  # Haven't seen them move in a while
    is_nav_failing: bool = False  # Same position for many steps (nav failure)
    needs_help: bool = False  # Low energy far from charger


@dataclass
class ResourceClaim:
    """Track who claimed which resource extractor."""

    agent_id: int
    extractor_position: tuple[int, int]
    resource_type: str
    step_claimed: int
    estimated_completion_step: int  # When they'll be done


@dataclass
class CraftQueueEntry:
    """Entry in the heart crafting queue."""

    agent_id: int
    step_entered: int
    has_all_resources: bool
    estimated_steps_to_assembler: int


class TeamCoordinator:
    """Coordinates multi-agent team behavior.

    Core philosophy: Be a good teammate by:
    1. Tracking what teammates are doing (position, movement, vibe)
    2. Understanding their intentions (vibe → intent mapping)
    3. Understanding their capabilities (inventory)
    4. Coordinating to avoid conflicts (resource claims, craft queue)
    5. Helping when needed (nav failure detection, energy warnings)
    """

    def __init__(self, agent_id: int, logger):
        self._agent_id = agent_id
        self._logger = logger

        # Vibe → Intent mapping
        self._vibe_intents = {
            "carbon_a": TeamRole.GATHERER_CARBON,
            "oxygen_a": TeamRole.GATHERER_OXYGEN,
            "germanium_a": TeamRole.GATHERER_GERMANIUM,
            "silicon_a": TeamRole.GATHERER_SILICON,
            "assembler_a": TeamRole.CRAFTER,
            "chest_a": TeamRole.DELIVERER,
            "charger_a": TeamRole.RECHARGER,
            "default": TeamRole.EXPLORER,
        }

    # ========================================================================
    # TEAMMATE OBSERVATION & TRACKING
    # ========================================================================

    def update_teammate_observations(self, state: HarvestState, obs) -> None:
        """Update teammate tracking from current observation.

        Scans observation for other agents, updates their:
        - Position and position history
        - Movement direction and velocity
        - Vibe (intent signal)
        - Inventory (capability)
        - Energy (need signal)
        """
        if not obs or not obs.tokens:
            return

        visible_teammates = self._scan_for_teammates(state, obs)

        for teammate_data in visible_teammates:
            agent_id = teammate_data["agent_id"]
            position = teammate_data["position"]
            vibe = teammate_data.get("vibe", "default")
            inventory = teammate_data.get("inventory", {})
            energy = teammate_data.get("energy")

            # Get or create teammate state
            if agent_id not in state.teammates:
                state.teammates[agent_id] = TeammateState(
                    agent_id=agent_id,
                    last_seen_step=state.step_count,
                    last_seen_position=position,
                )

            teammate = state.teammates[agent_id]

            # Update position tracking
            self._update_position_tracking(teammate, position, state.step_count)

            # Update intent/capability
            teammate.last_seen_vibe = vibe
            teammate.last_seen_inventory = inventory
            teammate.last_seen_energy = energy
            teammate.times_seen += 1

            # Infer role from vibe and behavior
            self._infer_teammate_role(state, teammate)

            # Check if teammate needs help
            self._check_if_needs_help(teammate, state)

            self._logger.debug(
                f"  👥 TEAMMATE {agent_id}: pos={position}, vibe={vibe}, "
                f"heading={teammate.heading_direction}, role={teammate.inferred_role}"
            )

        # Mark unseen teammates as potentially stale
        self._mark_stale_teammates(state)

    def _scan_for_teammates(self, state: HarvestState, obs) -> list[dict]:
        """Scan observation tokens for teammate agents."""
        teammates = []

        # Track which positions we've seen agents at (to avoid duplicates)
        agent_positions = {}

        for tok in obs.tokens:
            if tok.feature.name == "agent_id" and tok.value != self._agent_id:
                # Found another agent!
                agent_id = tok.value
                obs_r, obs_c = tok.location

                # Convert to world position
                # Assuming obs is centered with obs_hr, obs_wr offsets
                obs_hr = obs.height // 2
                obs_wr = obs.width // 2
                world_pos = (obs_r - obs_hr + state.row, obs_c - obs_wr + state.col)

                agent_positions[world_pos] = agent_id

        # Now collect all features for each agent position
        for pos, agent_id in agent_positions.items():
            inventory: dict[str, int] = {}
            teammate_data: dict[str, object] = {
                "agent_id": agent_id,
                "position": pos,
                "vibe": "default",
                "inventory": inventory,
                "energy": None,
            }

            # Scan for vibe, inventory, energy at this position
            obs_r = pos[0] - state.row + obs.height // 2
            obs_c = pos[1] - state.col + obs.width // 2

            for tok in obs.tokens:
                if tok.location != (obs_r, obs_c):
                    continue

                if tok.feature.name == "glyph":
                    teammate_data["vibe"] = self._glyph_id_to_name(tok.value)
                elif tok.feature.name == "energy":
                    teammate_data["energy"] = tok.value
                elif tok.feature.name in [
                    "carbon",
                    "oxygen",
                    "germanium",
                    "silicon",
                    "hearts",
                ]:
                    resource_name = (
                        tok.feature.name[0].upper()
                        if tok.feature.name != "hearts"
                        else "H"
                    )
                    inventory[resource_name] = tok.value

            teammates.append(teammate_data)

        return teammates

    def _glyph_id_to_name(self, glyph_id: int) -> str:
        """Convert glyph ID to vibe name."""
        # This is a placeholder - you'll need the actual glyph mapping
        # from your game configuration
        return "default"

    def _update_position_tracking(
        self, teammate: TeammateState, new_pos: tuple[int, int], current_step: int
    ) -> None:
        """Update position history and infer movement."""
        # Add to history
        teammate.position_history.append(new_pos)
        if len(teammate.position_history) > 10:
            teammate.position_history.pop(0)

        # Calculate velocity (cells per step)
        if len(teammate.position_history) >= 2:
            steps_elapsed = current_step - teammate.last_seen_step
            if steps_elapsed > 0:
                dist = abs(new_pos[0] - teammate.last_seen_position[0]) + abs(
                    new_pos[1] - teammate.last_seen_position[1]
                )
                teammate.velocity = dist / steps_elapsed

        # Infer heading direction from recent movement
        if len(teammate.position_history) >= 3:
            teammate.heading_direction = self._infer_heading(teammate.position_history)

        # Check if stationary
        if len(teammate.position_history) >= 3:
            recent_positions = teammate.position_history[-3:]
            teammate.is_stationary = len(set(recent_positions)) == 1

        # Check if nav failing (same position for 5+ steps)
        if len(teammate.position_history) >= 5:
            recent_positions = teammate.position_history[-5:]
            teammate.is_nav_failing = len(set(recent_positions)) == 1

        # Update last seen
        teammate.last_seen_position = new_pos
        teammate.last_seen_step = current_step

    def _infer_heading(self, position_history: list[tuple[int, int]]) -> Optional[str]:
        """Infer heading direction from position history."""
        if len(position_history) < 2:
            return None

        # Average direction over recent moves
        dr_total = 0
        dc_total = 0

        for i in range(1, len(position_history)):
            prev = position_history[i - 1]
            curr = position_history[i]
            dr_total += curr[0] - prev[0]
            dc_total += curr[1] - prev[1]

        # Determine primary direction
        if abs(dr_total) > abs(dc_total):
            return "south" if dr_total > 0 else "north"
        elif abs(dc_total) > abs(dr_total):
            return "east" if dc_total > 0 else "west"
        else:
            return None

    def _infer_teammate_role(
        self, state: HarvestState, teammate: TeammateState
    ) -> None:
        """Infer teammate's role from vibe and behavior."""
        # Start with vibe-based inference
        vibe_role = self._vibe_intents.get(teammate.last_seen_vibe, TeamRole.EXPLORER)

        # Refine based on inventory
        inventory = teammate.last_seen_inventory
        has_resources = any(inventory.get(r, 0) > 0 for r in ["C", "O", "Ge", "Si"])
        has_hearts = inventory.get("H", 0) > 0

        if has_hearts:
            inferred_role = TeamRole.DELIVERER
            confidence = 0.95
        elif has_resources and vibe_role == TeamRole.CRAFTER:
            inferred_role = TeamRole.CRAFTER
            confidence = 0.9
        elif teammate.last_seen_energy and teammate.last_seen_energy < 20:
            inferred_role = TeamRole.RECHARGER
            confidence = 0.85
        else:
            inferred_role = vibe_role
            confidence = 0.7

        teammate.inferred_role = inferred_role
        teammate.role_confidence = confidence

    def _check_if_needs_help(
        self, teammate: TeammateState, state: HarvestState
    ) -> None:
        """Check if teammate appears to need help."""
        # Low energy and not near charger
        if teammate.last_seen_energy and teammate.last_seen_energy < 10:
            # Check if near a charger
            near_charger = False
            if hasattr(state, "discovered_chargers"):
                for charger_pos in state.discovery.discovered_chargers:
                    dist = abs(charger_pos[0] - teammate.last_seen_position[0]) + abs(
                        charger_pos[1] - teammate.last_seen_position[1]
                    )
                    if dist <= 2:
                        near_charger = True
                        break

            if not near_charger:
                teammate.needs_help = True
                self._logger.warning(
                    f"  ⚠️  TEAMMATE {teammate.agent_id} needs help! "
                    f"Low energy ({teammate.last_seen_energy}) far from charger"
                )
        else:
            teammate.needs_help = False

    def _mark_stale_teammates(self, state: HarvestState) -> None:
        """Mark teammates we haven't seen in a while as frozen."""
        for teammate in state.teammates.values():
            steps_since_seen = state.step_count - teammate.last_seen_step
            if steps_since_seen > 20:
                teammate.is_frozen = True

    # ========================================================================
    # RESOURCE COORDINATION
    # ========================================================================

    def claim_extractor(
        self,
        state: HarvestState,
        extractor_pos: tuple[int, int],
        resource_type: str,
        estimated_steps: int = 10,
    ) -> bool:
        """Claim an extractor for exclusive use.

        Returns True if claim succeeded, False if already claimed.
        """
        # SHORT BLACKLIST: Check if extractor is temporarily blacklisted
        if extractor_pos in state.discovery.blacklisted_extractors:
            blacklist_age = (
                state.step_count - state.discovery.blacklisted_extractors[extractor_pos]
            )
            # Short 20-step blacklist - just enough to try other extractors first
            # This encourages exploration while still allowing retries
            if blacklist_age < 20:
                self._logger.debug(
                    f"  ❌ CLAIM BLOCKED: Extractor {extractor_pos} is blacklisted "
                    f"({20 - blacklist_age} steps remaining)"
                )
                return False
            else:
                # Blacklist expired, allow retry
                del state.discovery.blacklisted_extractors[extractor_pos]
                self._logger.debug(
                    f"  ♻️  Blacklist expired for {extractor_pos}, allowing retry"
                )

        # Check if already claimed by another agent
        if extractor_pos in state.resource_claims:
            claim = state.resource_claims[extractor_pos]
            # Check if claim is still valid (not timed out)
            if state.step_count - claim.step_claimed < 50:  # 50-step timeout
                if claim.agent_id != self._agent_id:
                    self._logger.debug(
                        f"  ❌ CLAIM FAILED: Extractor {extractor_pos} "
                        f"claimed by agent {claim.agent_id}"
                    )
                    return False

        # Claim it!
        state.resource_claims[extractor_pos] = ResourceClaim(
            agent_id=self._agent_id,
            extractor_position=extractor_pos,
            resource_type=resource_type,
            step_claimed=state.step_count,
            estimated_completion_step=state.step_count + estimated_steps,
        )

        self._logger.info(
            f"  ✅ CLAIMED: Extractor {extractor_pos} ({resource_type}) "
            f"for {estimated_steps} steps"
        )
        return True

    def release_extractor(
        self, state: HarvestState, extractor_pos: tuple[int, int]
    ) -> None:
        """Release a claimed extractor."""
        if extractor_pos in state.resource_claims:
            claim = state.resource_claims[extractor_pos]
            if claim.agent_id == self._agent_id:
                del state.resource_claims[extractor_pos]
                self._logger.info(f"  🔓 RELEASED: Extractor {extractor_pos}")

    def is_extractor_claimed(
        self, state: HarvestState, extractor_pos: tuple[int, int], by_other: bool = True
    ) -> bool:
        """Check if extractor is claimed.

        Args:
            by_other: If True, only return True if claimed by another agent
        """
        if extractor_pos not in state.resource_claims:
            return False

        claim = state.resource_claims[extractor_pos]

        # Check if claim is still valid
        if state.step_count - claim.step_claimed >= 50:
            # Expired, remove it
            del state.resource_claims[extractor_pos]
            return False

        if by_other:
            return claim.agent_id != self._agent_id
        else:
            return True

    def get_unclaimed_extractors(
        self, state: HarvestState, resource_type: str
    ) -> list[ExtractorInfo]:
        """Get list of extractors not claimed by teammates and not blacklisted."""
        extractors = state.discovery.extractors.get(resource_type, [])
        return [
            extractor
            for extractor in extractors
            if not self.is_extractor_claimed(state, extractor.position, by_other=True)
            and extractor.position
            not in state.discovery.blacklisted_extractors  # Don't return blacklisted extractors
        ]

    # ========================================================================
    # CRAFT QUEUE COORDINATION
    # ========================================================================

    def enter_craft_queue(
        self, state: HarvestState, has_all_resources: bool = True
    ) -> None:
        """Enter the heart crafting queue."""
        # Check if already in queue
        for entry in state.craft_queue:
            if entry.agent_id == self._agent_id:
                return  # Already in queue

        # Calculate estimated steps to assembler
        estimated_steps = 10  # Placeholder
        if hasattr(state, "stations") and "assembler" in state.discovery.stations:
            assembler_pos = state.discovery.stations["assembler"]
            if assembler_pos is None:
                self._logger.error("Assembler position is None")
                return
            dist = abs(assembler_pos[0] - state.row) + abs(assembler_pos[1] - state.col)
            estimated_steps = dist

        # Add to queue
        entry = CraftQueueEntry(
            agent_id=self._agent_id,
            step_entered=state.step_count,
            has_all_resources=has_all_resources,
            estimated_steps_to_assembler=estimated_steps,
        )
        state.craft_queue.append(entry)

        # Sort queue by priority:
        # 1. Has all resources (ready to craft)
        # 2. Closer to assembler
        # 3. Earlier entry (FIFO tiebreaker)
        state.craft_queue.sort(
            key=lambda e: (
                not e.has_all_resources,  # Ready crafters first
                e.estimated_steps_to_assembler,  # Closer first
                e.step_entered,  # Earlier first
            )
        )

        position = self.get_craft_queue_position(state)
        self._logger.info(
            f"  📋 ENTERED CRAFT QUEUE: Position {position}/{len(state.craft_queue)}"
        )

    def exit_craft_queue(self, state: HarvestState) -> None:
        """Exit the craft queue after crafting."""
        state.craft_queue = [
            e for e in state.craft_queue if e.agent_id != self._agent_id
        ]
        self._logger.info("  ✅ EXITED CRAFT QUEUE")

    def get_craft_queue_position(self, state: HarvestState) -> int:
        """Get our position in the craft queue (1-indexed)."""
        for i, entry in enumerate(state.craft_queue):
            if entry.agent_id == self._agent_id:
                return i + 1
        return -1  # Not in queue

    def is_my_turn_to_craft(self, state: HarvestState) -> bool:
        """Check if it's our turn to craft."""
        if not state.craft_queue:
            return True  # Queue empty, go ahead

        # We're first in queue
        return state.craft_queue[0].agent_id == self._agent_id

    # ========================================================================
    # COLLISION AVOIDANCE
    # ========================================================================

    def predict_teammate_positions(
        self, state: HarvestState, steps_ahead: int = 3
    ) -> dict[int, list[tuple[int, int]]]:
        """Predict where teammates will be in next N steps.

        Returns dict of agent_id -> [future_pos_1, future_pos_2, ...]
        """
        predictions = {}

        for agent_id, teammate in state.teammates.items():
            if teammate.is_frozen or not teammate.heading_direction:
                # Assume they stay in place
                predictions[agent_id] = [teammate.last_seen_position] * steps_ahead
                continue

            # Project along heading direction
            future_positions = []
            current_pos = teammate.last_seen_position

            direction_offsets = {
                "north": (-1, 0),
                "south": (1, 0),
                "east": (0, 1),
                "west": (0, -1),
            }

            dr, dc = direction_offsets.get(teammate.heading_direction, (0, 0))

            for _step in range(steps_ahead):
                # Project with some randomness (they might not move every step)
                if teammate.velocity > 0.5:  # Moving consistently
                    current_pos = (current_pos[0] + dr, current_pos[1] + dc)
                future_positions.append(current_pos)

            predictions[agent_id] = future_positions

        return predictions

    def will_collide_with_teammate(
        self, state: HarvestState, target_pos: tuple[int, int], steps_to_target: int = 1
    ) -> bool:
        """Check if moving to target will collide with a teammate."""
        predictions = self.predict_teammate_positions(
            state, steps_ahead=steps_to_target + 2
        )

        for agent_id, future_positions in predictions.items():
            if target_pos in future_positions[: steps_to_target + 1]:
                self._logger.debug(
                    f"  ⚠️  COLLISION RISK: Agent {agent_id} predicted at {target_pos}"
                )
                return True

        return False

    # ========================================================================
    # TEAM STATE MACHINE
    # ========================================================================

    def update_team_state(self, state: HarvestState) -> None:
        """Update team coordination state machine."""
        teammate_count = len([t for t in state.teammates.values() if not t.is_frozen])

        if teammate_count == 0:
            state.team_state = TeamState.SOLO
        elif state.team_state == TeamState.SOLO and teammate_count > 0:
            state.team_state = TeamState.COORDINATING
        elif state.team_state == TeamState.COORDINATING:
            # Determine if we should be leader or follower
            # Leader = lowest agent_id with resources
            active_ids = [self._agent_id] + [
                t.agent_id for t in state.teammates.values() if not t.is_frozen
            ]

            if self._agent_id == min(active_ids):
                state.team_state = TeamState.LEADER
                self._logger.info("  👑 BECAME TEAM LEADER")
            else:
                state.team_state = TeamState.FOLLOWER
                self._logger.info("  🤝 BECAME TEAM FOLLOWER")

    def get_my_role(self, state: HarvestState) -> Optional[TeamRole]:
        """Get our assigned role."""
        return state.my_role

    def should_defer_to_teammate(
        self, state: HarvestState, teammate: TeammateState, target_pos: tuple[int, int]
    ) -> bool:
        """Check if we should defer to a teammate for a target.

        Defer if:
        - They're closer
        - They have the same goal (inferred from vibe)
        - They have higher priority (lower agent_id or better position)
        """
        our_dist = abs(target_pos[0] - state.row) + abs(target_pos[1] - state.col)
        their_dist = abs(target_pos[0] - teammate.last_seen_position[0]) + abs(
            target_pos[1] - teammate.last_seen_position[1]
        )

        # They're closer
        if their_dist < our_dist:
            return True

        # Same distance, use agent_id as tiebreaker
        if their_dist == our_dist and teammate.agent_id < self._agent_id:
            return True

        return False

    def count_teammates_with_vibe_near(
        self,
        state: HarvestState,
        target_pos: tuple[int, int],
        vibe: str,
        radius: int = 2,
    ) -> int:
        """Count teammates with matching vibe within radius of target position.

        Used for vibe-based protocol coordination (e.g., vibe_check mission).

        Args:
            state: Current harvest state
            target_pos: Position to check around (e.g., assembler)
            vibe: Required vibe (e.g., "heart_a")
            radius: Maximum Manhattan distance to count as "near"

        Returns:
            Number of teammates with matching vibe nearby (excludes self)
        """
        count = 0
        for teammate in state.teammates.values():
            # Skip frozen or stale teammates
            if teammate.is_frozen:
                continue
            if state.step_count - teammate.last_seen_step > 10:
                continue

            # Check if teammate has matching vibe
            if teammate.last_seen_vibe != vibe:
                continue

            # Check if teammate is within radius
            dist = abs(teammate.last_seen_position[0] - target_pos[0]) + abs(
                teammate.last_seen_position[1] - target_pos[1]
            )
            if dist <= radius:
                count += 1

        return count
