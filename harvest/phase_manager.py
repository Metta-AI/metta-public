"""Phase management for harvest agents.

Manages transitions between different mission phases:
- GATHER: Collect resources from extractors
- ASSEMBLE: Craft hearts at assembler
- DELIVER: Deposit hearts in chest
- RECHARGE: Restore energy at charger

Adapts behavior based on mission profile (map size, energy availability).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .state import HarvestPhase, MissionProfile

if TYPE_CHECKING:
    from .state import HarvestState


class PhaseManager:
    """Manages phase transitions and mission profiling.

    Determines when to switch between phases based on:
    - Resource/energy levels
    - Mission completion criteria
    - Stuck/blocked conditions
    - Mission characteristics (map size, etc.)
    """

    def __init__(self, logger):
        """Initialize phase manager.

        Args:
            logger: Logger instance
        """
        self._logger = logger

    def create_mission_profile(self, state: HarvestState, map_manager) -> MissionProfile:
        """Create mission profile based on observed characteristics.

        Analyzes map size and other factors to determine mission type
        and set appropriate thresholds.

        Args:
            state: Agent state
            map_manager: Map manager

        Returns:
            Mission profile with adaptive thresholds
        """

        # Estimate map size from exploration
        if state.mission_profile is not None:
            return state.mission_profile

        # IMPROVED: Use distance between stations to estimate map size
        # This is more reliable than explored_count which can be very small early on
        max_station_distance = 0
        station_positions: list[tuple[int, int]] = []

        # Collect all known station positions
        if (charger := state.discovery.stations.charger) is not None:
            station_positions.append(charger)
        if (assembler := state.discovery.stations.assembler) is not None:
            station_positions.append(assembler)
        if (chest := state.discovery.stations.chest) is not None:
            station_positions.append(chest)

        # Calculate max distance between any two stations
        for i, pos1 in enumerate(station_positions):
            for pos2 in station_positions[i + 1 :]:
                dist = abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])  # Manhattan distance
                max_station_distance = max(max_station_distance, dist)

        # Calculate estimated total cells first
        estimated_total_cells = state.map_height * state.map_width

        # Use actual map size, not just station distances
        # Station distances can be misleading on large maps with clustered stations
        if max_station_distance == 0:
            explored_count = map_manager.get_explored_cell_count()
            # Use very conservative thresholds - assume larger map if unsure
            if explored_count < 100:  # Very early, not enough data
                map_size = "medium"  # Default to medium
            elif explored_count < 900:  # ~30x30
                map_size = "small"
            elif explored_count < 10000:  # ~100x100
                map_size = "medium"
            else:
                map_size = "large"
        else:
            # Classify based on BOTH station distance AND total map area
            # This handles large maps with clustered stations (like machina_1)
            if estimated_total_cells >= 100000:  # >= 316x316
                map_size = "large"
            elif estimated_total_cells >= 10000:  # >= 100x100
                map_size = "medium"
            elif max_station_distance <= 10:
                map_size = "small"
            elif max_station_distance <= 40:
                map_size = "medium"
            else:
                map_size = "large"
        num_stations = len(station_positions)
        station_density = (num_stations / max(1, estimated_total_cells)) * 10000 if num_stations > 0 else 0.0

        profile = MissionProfile(
            map_size=map_size,
            estimated_total_cells=estimated_total_cells,
            station_density=station_density,
            max_station_distance=max_station_distance,
        )

        self._logger.info(
            f"  PROFILE: Created mission profile - "
            f"map_size={map_size}, "
            f"total_cells={estimated_total_cells}, "
            f"station_density={station_density:.2f}, "
            f"max_station_dist={max_station_distance}, "
            f"recharge=({profile.recharge_low}, {profile.recharge_high})"
        )

        return profile

    def should_enter_recharge(self, state: HarvestState, mission_profile: MissionProfile | None) -> bool:
        """Check if agent should enter RECHARGE phase.

        Args:
            state: Agent state
            mission_profile: Mission profile with thresholds (or None for defaults)

        Returns:
            True if should enter recharge
        """
        # If agent has all resources to craft, skip forced recharge
        if self._has_crafting_resources(state):
            self._logger.debug(
                f"  PHASE: Has all resources for crafting - NOT entering RECHARGE (energy={state.energy})"
            )
            return False

        # In ASSEMBLE phase with all resources, allow crafting completion before recharging
        # to prevent oscillation between ASSEMBLE and RECHARGE phases
        if state.phase == HarvestPhase.ASSEMBLE and self._has_crafting_resources(state):
            # Check if we're adjacent to the assembler (distance <= 2)
            assembler_pos = state.discovery.stations.assembler
            adjacent_to_assembler = False
            if assembler_pos:
                distance = abs(state.row - assembler_pos[0]) + abs(state.col - assembler_pos[1])
                adjacent_to_assembler = distance <= 2  # Within 2 cells = can reach with 1-2 moves

            # Use VERY LOW threshold - agent has all resources, just needs enough to reach assembler
            # Adjacent to assembler: only need 1 energy to move into it
            # Far from assembler: need at least 3 energy to make a few moves
            energy_threshold = 1 if adjacent_to_assembler else 3

            if state.energy >= energy_threshold:
                self._logger.info(
                    f"  PHASE: In ASSEMBLE with all resources (energy={state.energy}, "
                    f"near_assembler={adjacent_to_assembler}), skipping recharge to complete crafting first!"
                )
                return False
            else:
                self._logger.warning(
                    f"  PHASE: In ASSEMBLE but energy={state.energy} is too low (need {energy_threshold}), "
                    "entering RECHARGE despite having resources!"
                )

        # Check if recharge is blacklisted (due to timeout/oscillation)
        if state.step_count < state.recharge_blocked_until_step:
            self._logger.debug(
                f"  PHASE: RECHARGE blacklisted until step {state.recharge_blocked_until_step} "
                f"(current: {state.step_count})"
            )
            return False

        # Use defaults if no profile yet
        if mission_profile is None:
            mission_profile = MissionProfile(map_size="medium")

        # Critical energy - MUST recharge immediately
        # BUT: Don't enter recharge if charger is too far away (would create death spiral)
        if state.energy <= mission_profile.recharge_critical:
            charger_pos = state.discovery.stations.charger
            if charger_pos:
                distance = abs(state.row - charger_pos[0]) + abs(state.col - charger_pos[1])
                # If charger is further than current energy, can't reach it - don't enter recharge
                # Stay in gather phase and hope to extract resources (gives +1 energy)
                if distance > state.energy + 1:  # +1 for safety margin
                    self._logger.warning(
                        f"  PHASE: Critical energy={state.energy} but charger at distance={distance} "
                        f"is unreachable. NOT entering RECHARGE to avoid death spiral."
                    )
                    return False
            self._logger.info(f"  PHASE: Low energy ({state.energy}), entering RECHARGE immediately")
            return True

        # Low energy - enter recharge phase
        if state.energy <= mission_profile.recharge_low:
            # Only if we have a charger
            if state.discovery.stations.charger is not None or state.discovery.discovered_chargers:
                self._logger.info(f"  PHASE: Low energy ({state.energy}), entering RECHARGE")
                return True

        return False

    def should_exit_recharge(self, state: HarvestState, mission_profile: MissionProfile | None) -> bool:
        """Check if agent should exit RECHARGE phase.

        Args:
            state: Agent state
            mission_profile: Mission profile with thresholds (or None for defaults)

        Returns:
            True if should exit recharge
        """
        # Use defaults if no profile yet
        if mission_profile is None:
            mission_profile = MissionProfile(map_size="medium")

        # EMERGENCY EXIT: If stuck in low-energy recharge for 100+ steps, force exit
        # This prevents death spiral where agent can't reach charger
        if state.energy <= 2 and state.phase == HarvestPhase.RECHARGE:
            # Track when we entered low-energy recharge
            if not hasattr(state, '_low_energy_recharge_start_step'):
                state._low_energy_recharge_start_step = state.step_count

            steps_stuck = state.step_count - state._low_energy_recharge_start_step
            if steps_stuck >= 100:
                self._logger.warning(
                    f"  PHASE: EMERGENCY EXIT from RECHARGE after {steps_stuck} steps at energy={state.energy}"
                )
                # Blacklist recharge for 50 steps to force gathering
                state.recharge_blocked_until_step = state.step_count + 50
                delattr(state, '_low_energy_recharge_start_step')
                return True
        else:
            # Clear tracking if energy is good
            if hasattr(state, '_low_energy_recharge_start_step'):
                delattr(state, '_low_energy_recharge_start_step')

        # AGGRESSIVE EXIT: If agent needs resources, exit recharge earlier to gather
        # BUT only if agent is actually AT a charger and getting energy
        # If agent is just navigating TO a charger, let it finish the trip
        has_resources = self._has_crafting_resources(state)
        if not has_resources:
            # Check if agent is adjacent to the discovered charger
            is_at_charger = False
            current_pos = (state.row, state.col)
            if state.discovery.stations.charger is not None:
                charger_pos = state.discovery.stations.charger
                # Manhattan distance check for adjacency (distance == 1)
                dist = abs(current_pos[0] - charger_pos[0]) + abs(current_pos[1] - charger_pos[1])
                if dist <= 1:  # Adjacent or at charger
                    is_at_charger = True

            # Only exit early if AT a charger (not just navigating to one)
            if is_at_charger and state.energy >= 35:
                self._logger.info(
                    f"  PHASE: Need resources, exiting RECHARGE early at energy={state.energy} "
                    f"(at charger) to continue gathering"
                )
                return True

        # Stay in recharge until sufficiently charged (for crafting/delivery phases)
        if state.energy >= mission_profile.recharge_high:
            self._logger.info(f"  PHASE: Recharged to {state.energy}, exiting RECHARGE")
            return True

        return False

    def determine_next_phase(self, state: HarvestState, mission_profile: MissionProfile | None) -> HarvestPhase:
        """Determine what phase to enter next.

        Args:
            state: Agent state
            mission_profile: Mission profile (or None for defaults)

        Returns:
            Next phase to enter
        """

        # Different logic when ALREADY in recharge vs need to enter
        if state.phase == HarvestPhase.RECHARGE:
            # OPPORTUNISTIC DELIVERY: If stuck in recharge with hearts, prioritize delivery
            # Require at least 30 energy to navigate (provides buffer for 20-25 moves)
            steps_in_recharge = state.step_count - state.recharge_phase_start_step
            if (
                steps_in_recharge > 100
                and state.hearts > 0
                and state.energy >= 30  # Changed from > 10 to >= 30 for navigation buffer
                and state.discovery.stations.chest is not None
            ):
                self._logger.info(
                    f"  PHASE: Opportunistic delivery - stuck in RECHARGE for {steps_in_recharge} steps "
                    f"with {state.hearts} hearts (energy={state.energy}). Transitioning to DELIVER."
                )
                return HarvestPhase.DELIVER

            # OPPORTUNISTIC CRAFTING: If stuck in recharge for a long time with full resources,
            # prioritize completing the mission over optimal energy management
            has_resources = self._has_crafting_resources(state)

            # Log stuck state for debugging when has resources
            if has_resources and steps_in_recharge > 10:
                self._logger.warning(
                    f"  ⚠️  RECHARGE WITH RESOURCES: {steps_in_recharge} steps, "
                    f"energy={state.energy}, "
                    f"assembler={state.discovery.stations.assembler}, "
                    f"assembler_blocked_until={state.assembler_blocked_until_step}, current_step={state.step_count}"
                )

            if steps_in_recharge > 50:
                self._logger.warning(
                    f"  ⚠️  STUCK IN RECHARGE: {steps_in_recharge} steps, "
                    f"has_resources={has_resources}, energy={state.energy}, "
                    f"assembler={state.discovery.stations.assembler}, "
                    f"assembler_blocked_until={state.assembler_blocked_until_step}, current_step={state.step_count}"
                )

            # Opportunistic crafting when stuck with resources
            # Lower energy threshold when agent has all resources to prevent getting stuck in RECHARGE
            min_energy_threshold = 1 if has_resources else 3
            if steps_in_recharge > 30 and has_resources:
                # Stuck for 30+ steps with all resources - accept ZERO energy, just escape!
                min_energy_threshold = 0
                self._logger.error(
                    f"  🚨 RECHARGE LIMBO: Stuck for {steps_in_recharge} steps with resources, "
                    f"FORCING escape with energy={state.energy} (allowing ZERO energy crafting!)"
                )
            elif steps_in_recharge > 100:
                # Stuck for 100+ steps - accept ANY energy, just escape!
                min_energy_threshold = 1
                self._logger.error(
                    f"  🚨 RECHARGE LIMBO: Stuck for {steps_in_recharge} steps, "
                    f"FORCING escape with energy={state.energy}"
                )
            elif steps_in_recharge > 50:
                # Stuck for 50+ steps - be very aggressive
                min_energy_threshold = 1
                self._logger.warning(
                    f"  ⚠️  RECHARGE LIMBO: Stuck for {steps_in_recharge} steps, "
                    f"lowering threshold to {min_energy_threshold}"
                )

            # Prioritize crafting immediately when all resources are available
            if has_resources:
                # Check if assembler is known and not blocked
                assembler_pos = state.discovery.stations.assembler
                assembler_not_blocked = state.assembler_blocked_until_step <= state.step_count

                if state.discovery.stations.assembler is not None and assembler_not_blocked:
                    # Craft immediately if we have resources and minimum energy
                    if state.energy >= min_energy_threshold:
                        self._logger.info(
                            f"  🎯 PHASE: IMMEDIATE CRAFTING - Have all resources, energy={state.energy}, "
                            f"assembler at {assembler_pos}. Transitioning to ASSEMBLE!"
                        )
                        return HarvestPhase.ASSEMBLE
                    else:
                        self._logger.warning(
                            f"  ⚠️  Have all resources but energy={state.energy} < threshold={min_energy_threshold}, "
                            f"waiting to charge"
                        )
                elif state.discovery.stations.assembler is not None:
                    # Assembler known but blocked - wait or explore
                    self._logger.warning(
                        f"  PHASE: Have all resources but assembler blocked until step "
                        f"{state.assembler_blocked_until_step} (current: {state.step_count})"
                    )
                else:
                    # Assembler unknown - explore to find it
                    self._logger.warning(
                        "  PHASE: Have all resources but assembler position unknown, "
                        "exploring to find it. Transitioning to GATHER."
                    )
                    return HarvestPhase.GATHER

            # For comparison: also log the "stuck for a long time" case
            if steps_in_recharge > 100 and has_resources:
                self._logger.error(
                    f"  🚨 DEBUG: Stuck in RECHARGE for {steps_in_recharge} steps with resources, "
                    f"but opportunistic crafting didn't trigger! (assembler={state.discovery.stations.assembler})"
                )

            # Already recharging - stay until fully charged
            if not self.should_exit_recharge(state, mission_profile):
                return HarvestPhase.RECHARGE
            # Else: fully charged, can proceed to other phases below

        # Check resources before recharge; agents with all resources should craft
        if state.hearts > 0:
            if state.discovery.stations.chest is not None:
                return HarvestPhase.DELIVER
            else:
                # Don't have chest yet, keep gathering to find it
                return HarvestPhase.GATHER

        # If we have enough resources, craft hearts (BEFORE checking recharge!)
        has_resources = self._has_crafting_resources(state)
        if has_resources:
            # Check if assembler is temporarily blacklisted due to timeout
            if state.assembler_blocked_until_step > state.step_count:
                # Clear blacklist when agent has all resources (compass navigation can handle low confidence)
                steps_remaining = state.assembler_blocked_until_step - state.step_count
                position_confidence = state.belief.position.confidence if state.belief else 0.0
                self._logger.warning(
                    f"  🔓 UNBLOCKING ASSEMBLER: Has all resources (position_conf={position_confidence:.2f}), "
                    f"clearing {steps_remaining}-step blacklist to allow crafting with compass navigation!"
                )
                state.assembler_blocked_until_step = 0

            if state.discovery.stations.assembler is not None:
                # Check if assembler position is uncertain
                if state.discovery.stations.assembler_uncertain:
                    # Position is uncertain but we have an approximate location
                    # Navigate there and use observation-based re-discovery
                    self._logger.warning(
                        f"  🔍 PHASE: Assembler position UNCERTAIN at {state.discovery.stations.assembler}, "
                        f"entering ASSEMBLE to navigate + visually re-discover"
                    )
                    return HarvestPhase.ASSEMBLE
                else:
                    # Position is certain - ready to craft!
                    position_confidence = state.belief.position.confidence if state.belief else 0.0

                    # Observation-based crafting can handle low position confidence
                    self._logger.info(
                        f"  ✅ PHASE: Ready to craft! Has resources and assembler "
                        f"at {state.discovery.stations.assembler}, position_conf={position_confidence:.2f}"
                    )
                    return HarvestPhase.ASSEMBLE
            else:
                # Don't have assembler yet, keep gathering to find it
                self._logger.warning("  ⚠️ NO ASSEMBLER: Have all resources but assembler position unknown!")
                return HarvestPhase.GATHER

        # Check recharge AFTER resource check (so agents with all resources craft first!)
        if self.should_enter_recharge(state, mission_profile):
            return HarvestPhase.RECHARGE

        # Otherwise, gather resources
        return HarvestPhase.GATHER

    def _has_crafting_resources(self, state: HarvestState) -> bool:
        """Check if agent has enough resources to craft.

        Args:
            state: Agent state

        Returns:
            True if has all required resources
        """
        if state.discovery.heart_recipe is None:
            self._logger.debug("  CRAFT CHECK: No recipe known yet")
            return False

        missing = []
        for resource, amount in state.discovery.heart_recipe.items():
            if resource == "energy":
                continue

            current_amount = getattr(state, resource, 0)
            if current_amount < amount:
                missing.append(f"{resource}:{current_amount}/{amount}")

        if missing:
            self._logger.debug(f"  CRAFT CHECK: Missing resources: {', '.join(missing)}")
            return False

        # Has all resources!
        self._logger.info(
            f"  CRAFT CHECK: ✓ Has all resources! "
            f"C:{state.carbon}/10 O:{state.oxygen}/10 G:{state.germanium}/2 Si:{state.silicon}/30"
        )
        return True

    def transition_phase(self, state: HarvestState, new_phase: HarvestPhase, reason: str = ""):
        """Transition to a new phase.

        Updates state and logs transition.

        Args:
            state: Agent state
            new_phase: Phase to transition to
            reason: Reason for transition (for logging)
        """

        if state.phase == new_phase:
            return  # Already in this phase

        old_phase = state.phase
        state.phase = new_phase

        # Phase-specific setup
        if new_phase == HarvestPhase.RECHARGE:
            state.recharge_phase_start_step = state.step_count
            state.recharge_failed_attempts = 0
        elif new_phase == HarvestPhase.ASSEMBLE:
            state.assemble_phase_start_step = state.step_count

            # DON'T clear assembler position even with low confidence!
            # The assembler position is valuable for pathfinding, and pathfinding
            # uses obs validation anyway so it's safe to use even with drift.
            # This matches how extractors are handled - we keep their positions.
        elif new_phase == HarvestPhase.GATHER:
            state.gather_phase_start_step = state.step_count

        # Clear cached path on phase transition
        state.nav.cached_path = None
        state.nav.cached_path_target = None

        reason_str = f" ({reason})" if reason else ""
        self._logger.info(f"  PHASE: {old_phase.value} → {new_phase.value}{reason_str}")

    def check_recharge_timeout(self, state: HarvestState, timeout_threshold: int = 50) -> bool:
        """Check if agent is timing out in RECHARGE phase.

        Args:
            state: Agent state
            timeout_threshold: Steps in recharge to trigger timeout

        Returns:
            True if timing out in recharge
        """

        if state.phase != HarvestPhase.RECHARGE:
            return False

        steps_in_recharge = state.step_count - state.recharge_phase_start_step

        if steps_in_recharge > timeout_threshold:
            self._logger.warning(
                f"  PHASE: Timing out in RECHARGE for {steps_in_recharge} steps! "
                f"Failed attempts: {state.recharge_failed_attempts}"
            )
            return True

        return False

    def increment_recharge_failures(self, state: HarvestState):
        """Increment recharge failure counter.

        Args:
            state: Agent state
        """
        state.recharge_failed_attempts += 1

        if state.recharge_failed_attempts > 5:
            self._logger.warning(
                f"  PHASE: {state.recharge_failed_attempts} recharge failures! Charger may be unreachable or broken."
            )

    def check_assemble_timeout(self, state: HarvestState, timeout_threshold: int = 100) -> bool:
        """Check if agent is timing out in ASSEMBLE phase.

        The ASSEMBLE phase should be quick - agent should navigate to assembler
        and craft within ~50-100 steps. If timing out longer, assembler is likely
        unreachable and agent should revert to GATHER phase.

        Args:
            state: Agent state
            timeout_threshold: Steps in assemble to trigger timeout (default 100)

        Returns:
            True if timing out in assemble
        """

        if state.phase != HarvestPhase.ASSEMBLE:
            return False

        steps_in_assemble = state.step_count - state.assemble_phase_start_step

        if steps_in_assemble > timeout_threshold:
            self._logger.warning(
                f"  PHASE: Timing out in ASSEMBLE for {steps_in_assemble} steps! "
                f"Assembler likely unreachable. Reverting to GATHER."
            )
            return True

        return False

    def should_explore_for_resources(self, state: HarvestState) -> bool:
        """Check if agent should explore to find more resources.

        Args:
            state: Agent state

        Returns:
            True if should explore
        """
        if state.discovery.heart_recipe is None:
            return True  # Don't know recipe yet, explore

        # Check if we've found all required resource types
        required_resources = set()
        for resource in state.discovery.heart_recipe.keys():
            if resource != "energy":
                required_resources.add(resource)

        missing_resources = required_resources - state.discovery.found_resource_types

        if missing_resources:
            self._logger.info(f"  PHASE: Missing resources {missing_resources}, continuing exploration")
            return True

        return False

    def should_explore_for_stations(self, state: HarvestState) -> bool:
        """Check if agent should explore to find stations.

        Args:
            state: Agent state

        Returns:
            True if should explore for stations
        """
        # Need assembler to craft
        if state.discovery.stations.assembler is None:
            return True

        # Need chest to deliver
        if state.discovery.stations.chest is None:
            return True

        # Need charger to recharge
        if state.discovery.stations.charger is None and not state.discovery.discovered_chargers:
            return True

        return False

    def get_next_resource_to_gather(self, state: HarvestState) -> str | None:
        """Determine which resource to gather next.

        Prioritizes resources we need for heart recipe.

        Args:
            state: Agent state

        Returns:
            Resource type to gather, or None if complete
        """
        if state.discovery.heart_recipe is None:
            # Don't know recipe yet - gather any resource we can find
            for resource_type in ["carbon", "oxygen", "germanium", "silicon"]:
                if state.discovery.extractors[resource_type]:
                    return resource_type
            return None

        # Check what we need for the recipe
        for resource, amount_needed in state.discovery.heart_recipe.items():
            if resource == "energy":
                continue

            current_amount = getattr(state, resource, 0)

            if current_amount < amount_needed:
                # Need this resource - check if we have an extractor for it
                if state.discovery.extractors[resource]:
                    return resource

        # Have everything we need
        return None

    def estimate_energy_for_task(self, state: HarvestState, task_distance: int) -> int:
        """Estimate energy needed for a task.

        Args:
            state: Agent state
            task_distance: Estimated distance to complete task

        Returns:
            Estimated energy cost
        """
        # Basic cost: 1 energy per move
        movement_cost = task_distance

        # Add buffer for errors (20%)
        buffer = int(movement_cost * 0.2)

        total_estimate = movement_cost + buffer

        return total_estimate

    def has_energy_for_task(self, state: HarvestState, task_distance: int) -> bool:
        """Check if agent has enough energy for a task.

        Args:
            state: Agent state
            task_distance: Estimated distance for task

        Returns:
            True if has enough energy
        """
        needed_energy = self.estimate_energy_for_task(state, task_distance)

        return state.energy >= needed_energy
