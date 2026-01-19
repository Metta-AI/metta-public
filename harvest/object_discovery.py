"""Object discovery from observations.

Scans observations to discover stations (chargers, assemblers, chests)
and resource extractors, tracking their positions and states.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import FeatureNames
from .discovery_state_manager import DiscoveryStateManager
from .particle_filter import Position
from .state import ChargerInfo
from .types import ExtractorInfo

if TYPE_CHECKING:
    from mettagrid.simulator.interface import AgentObservation

    from .state import HarvestState


class ObjectDiscovery:
    """Discovers objects from agent observations.

    Scans observation tokens to find:
    - Stations: chargers, assemblers, chests
    - Extractors: carbon, oxygen, germanium, silicon
    - Resources and state information

    Updates state with discovered objects and their properties.
    """

    def __init__(self, obs_hr: int, obs_wr: int, logger):
        """Initialize object discovery.

        Args:
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            logger: Logger instance
        """
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._logger = logger

    def discover_objects_from_observation(self, state: HarvestState, obs: AgentObservation, tag_names: dict[int, str]):
        """Scan observation and discover all objects.

        Updates state with newly discovered stations and extractors.

        Args:
            state: Agent state to update
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        if not obs.tokens:
            self._logger.debug(f"  DISCOVERY: No tokens in observation (step {state.step_count})")
            return

        # Check belief confidence before storing discoveries
        # Use different thresholds for initial discovery vs updates
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        assembler_known = state.discovery.stations.assembler is not None
        chest_known = state.discovery.stations.chest is not None

        # Thresholds
        initial_threshold = 0.15  # Allow initial discovery at lower confidence
        update_threshold = 0.30  # Require higher confidence to update existing

        # DEBUG: Track what we're scanning
        tag_tokens = [tok for tok in obs.tokens if tok.feature.name == "tag"]
        if tag_tokens:
            tag_list = [tag_names.get(tok.value, f"unknown_{tok.value}").lower() for tok in tag_tokens]
            self._logger.debug(
                f"  DISCOVERY: Scanning {len(tag_tokens)} tags at step {state.step_count}: {', '.join(tag_list)}"
            )
        else:
            self._logger.debug(
                f"  DISCOVERY: No tag tokens in observation (step {state.step_count}, total tokens: {len(obs.tokens)})"
            )

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()
            obs_row, obs_col = tok.location

            # Convert observation position to world position
            world_row = obs_row - self._obs_hr + state.row
            world_col = obs_col - self._obs_wr + state.col

            # Reject objects with invalid positions (position drift detection)
            if world_row < 0 or world_row >= state.map_height or world_col < 0 or world_col >= state.map_width:
                self._logger.warning(
                    f"  DRIFT: Rejecting {tag_name} at invalid position ({world_row}, {world_col}) - "
                    f"agent_pos=({state.row}, {state.col}), obs_pos=({obs_row}, {obs_col}), "
                    f"map_bounds=(0-{state.map_height - 1}, 0-{state.map_width - 1})"
                )
                continue

            # Discover stations with confidence thresholds
            # Chargers use deduplication; assembler/chest use different thresholds for initial vs update
            if "charger" in tag_name:
                self._discover_charger(state, world_row, world_col)
            elif "assembler" in tag_name:
                # Determine threshold based on whether we already have an assembler
                threshold = update_threshold if assembler_known else initial_threshold
                if belief_conf < threshold:
                    self._logger.debug(
                        f"  DISCOVERY: SKIPPING assembler {'update' if assembler_known else 'initial'} at "
                        f"obs({obs_row}, {obs_col}) → world({world_row}, {world_col}) "
                        f"due to low belief confidence ({belief_conf:.2f} < {threshold:.2f})"
                    )
                else:
                    self._logger.debug(
                        f"  DISCOVERY: Found assembler tag at obs({obs_row}, {obs_col}) → "
                        f"world({world_row}, {world_col}) (belief_conf={belief_conf:.2f}, "
                        f"{'update' if assembler_known else 'initial'})"
                    )
                    self._discover_assembler(state, world_row, world_col)
            elif "chest" in tag_name:
                # Determine threshold based on whether we already have a chest
                threshold = update_threshold if chest_known else initial_threshold
                if belief_conf < threshold:
                    self._logger.debug(
                        f"  DISCOVERY: SKIPPING chest {'update' if chest_known else 'initial'} at "
                        f"obs({obs_row}, {obs_col}) → world({world_row}, {world_col}) "
                        f"due to low belief confidence ({belief_conf:.2f} < {threshold:.2f})"
                    )
                else:
                    self._logger.debug(
                        f"  DISCOVERY: Found chest tag at obs({obs_row}, {obs_col}) → world({world_row}, {world_col}) "
                        f"(belief_conf={belief_conf:.2f}, {'update' if chest_known else 'initial'})"
                    )
                    self._discover_chest(state, world_row, world_col)

            # Discover extractors with confidence threshold
            # Low threshold (0.10) since extractors are less critical and deduplication handles nearby discoveries
            elif "carbon_extractor" in tag_name:
                if belief_conf >= 0.10:
                    self._discover_extractor(state, world_row, world_col, "carbon", tok.location)
                else:
                    self._logger.debug(f"  DISCOVERY: SKIPPING carbon (conf={belief_conf:.2f})")
            elif "oxygen_extractor" in tag_name:
                if belief_conf >= 0.10:
                    self._logger.debug(
                        f"  DISCOVERY: Attempting oxygen discovery at ({world_row}, {world_col}), "
                        f"conf={belief_conf:.2f}"
                    )
                    self._discover_extractor(state, world_row, world_col, "oxygen", tok.location)
                else:
                    self._logger.debug(f"  DISCOVERY: SKIPPING oxygen (conf={belief_conf:.2f})")
            elif "germanium_extractor" in tag_name:
                if belief_conf >= 0.10:
                    self._discover_extractor(state, world_row, world_col, "germanium", tok.location)
                else:
                    self._logger.debug(f"  DISCOVERY: SKIPPING germanium (conf={belief_conf:.2f})")
            elif "silicon_extractor" in tag_name:
                if belief_conf >= 0.10:
                    self._logger.debug(
                        f"  DISCOVERY: Attempting silicon discovery at ({world_row}, {world_col}), "
                        f"conf={belief_conf:.2f}"
                    )
                    self._discover_extractor(state, world_row, world_col, "silicon", tok.location)
                else:
                    self._logger.debug(f"  DISCOVERY: SKIPPING silicon (conf={belief_conf:.2f})")

    def _discover_charger(self, state: HarvestState, row: int, col: int):
        """Discover a charger station.

        Args:
            state: Agent state
            row: Charger row
            col: Charger column
        """
        pos = Position(row, col)

        # Check if we've already discovered this charger (with proximity tolerance for position drift)
        # If we discover a charger within 3 cells of an existing one, it's likely the same
        for existing_pos in state.discovery.discovered_chargers:
            dist = abs(existing_pos[0] - pos[0]) + abs(existing_pos[1] - pos[1])

            if dist == 0:
                # Exact match - already discovered
                return
            elif dist <= 3:
                # Nearby charger - likely same one, position drifted
                # KEEP original position stable (don't update!) to prevent oscillation
                self._logger.debug(
                    f"  🔧 DEDUP: Matched charger at {pos} "
                    f"to existing at {existing_pos} (drift: {dist}) - keeping original"
                )
                return

        # New charger - discover it using manager
        pos_tuple = (pos.row, pos.col)
        DiscoveryStateManager.register_charger(state.discovery, pos_tuple, ChargerInfo(position=pos_tuple))

        self._logger.info(
            f"  DISCOVER: Found charger at {pos} (total chargers: {len(state.discovery.discovered_chargers)})"
        )

    def _discover_assembler(self, state: HarvestState, row: int, col: int):
        """Discover an assembler station.

        Args:
            state: Agent state
            row: Assembler row
            col: Assembler column
        """
        pos = Position(row, col)

        # Update assembler tracking for tethering
        state.last_assembler_seen_step = state.step_count

        # Store position as anchor if we have reasonable confidence
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf >= 0.5 and state.assembler_area_position is None:
            state.assembler_area_position = (state.row, state.col)
            self._logger.warning(
                f"  📍 ANCHOR: Stored assembler area position {state.assembler_area_position} (conf={belief_conf:.2f})"
            )
        elif belief_conf >= 0.7:
            # Update anchor if we get even better confidence
            state.assembler_area_position = (state.row, state.col)
            self._logger.warning(
                f"  📍 ANCHOR (updated): Stored assembler area position {state.assembler_area_position} "
                f"(conf={belief_conf:.2f})"
            )

        # Only keep ONE assembler position - always use most recent observation
        if state.discovery.stations.assembler != pos:
            # Detect position drift via conflicting station positions
            if state.discovery.stations.assembler is not None:
                old_pos = state.discovery.stations.assembler
                distance = abs(pos[0] - old_pos[0]) + abs(pos[1] - old_pos[1])

                # If "new" position is far from old, it's likely the SAME assembler
                # seen from a drifted position. Only accept if within 2 cells
                # (accounts for observation parallax) OR if we've seen the new position
                # multiple times (self-correction when original was wrong).
                if distance > 2:
                    # Track consecutive observations at this alternate position
                    pos_tuple = (pos.row, pos.col)
                    obs_count = DiscoveryStateManager.add_alternate_observation(
                        state.discovery, "assembler", pos_tuple
                    )

                    # If we keep seeing it at this position, update (original was likely wrong)
                    if obs_count >= 3:
                        self._logger.warning(
                            f"  POSITION CORRECTION: Updating assembler from {old_pos} to {pos} "
                            f"(seen {obs_count}x at new position - original was likely wrong)"
                        )
                        DiscoveryStateManager.clear_alternate_observations(state.discovery, "assembler")
                        pos_tuple = (pos.row, pos.col)
                        DiscoveryStateManager.set_station(state.discovery, "assembler", pos_tuple)
                        return

                    self._logger.debug(
                        f"  DRIFT DETECTED: Assembler at {pos} vs {old_pos} "
                        f"(distance={distance}, obs_count={obs_count}/3)"
                    )
                    return  # Don't update yet - need more observations

            pos_tuple = (pos.row, pos.col)
            DiscoveryStateManager.set_station(state.discovery, "assembler", pos_tuple)
            DiscoveryStateManager.clear_alternate_observations(state.discovery, "assembler")
            self._logger.info(f"  DISCOVER: Found assembler at {pos}")

    def _discover_chest(self, state: HarvestState, row: int, col: int):
        """Discover a chest (heart deposit location).

        Args:
            state: Agent state
            row: Chest row
            col: Chest column
        """
        pos = Position(row, col)

        # Only keep ONE chest position - always use most recent observation
        if state.discovery.stations.chest != pos:
            # Detect position drift via conflicting station positions
            if state.discovery.stations.chest is not None:
                old_pos = state.discovery.stations.chest
                distance = abs(pos[0] - old_pos[0]) + abs(pos[1] - old_pos[1])

                # Only accept new position if within 2 cells of old
                # OR if we've seen the new position multiple times (self-correction)
                if distance > 2:
                    # Track consecutive observations at this alternate position
                    pos_tuple = (pos.row, pos.col)
                    obs_count = DiscoveryStateManager.add_alternate_observation(state.discovery, "chest", pos_tuple)

                    # If we keep seeing it at this position, update (original was likely wrong)
                    if obs_count >= 3:
                        self._logger.warning(
                            f"  POSITION CORRECTION: Updating chest from {old_pos} to {pos} "
                            f"(seen {obs_count}x at new position - original was likely wrong)"
                        )
                        DiscoveryStateManager.clear_alternate_observations(state.discovery, "chest")
                        pos_tuple = (pos.row, pos.col)
                        DiscoveryStateManager.set_station(state.discovery, "chest", pos_tuple)
                        return

                    self._logger.debug(
                        f"  DRIFT DETECTED: Chest at {pos} vs {old_pos} (distance={distance}, obs_count={obs_count}/3)"
                    )
                    return  # Don't update yet - need more observations

            pos_tuple = (pos.row, pos.col)
            DiscoveryStateManager.set_station(state.discovery, "chest", pos_tuple)
            DiscoveryStateManager.clear_alternate_observations(state.discovery, "chest")
            self._logger.info(f"  DISCOVER: Found chest at {pos}")

    def _discover_extractor(
        self,
        state: HarvestState,
        row: int,
        col: int,
        resource_type: str,
        obs_location: tuple[int, int],
    ):
        """Discover a resource extractor.

        Args:
            state: Agent state
            row: Extractor row (world coordinates)
            col: Extractor column (world coordinates)
            resource_type: Resource type ("carbon", "oxygen", "germanium", "silicon")
            obs_location: Location in observation where extractor was seen
        """
        pos = (row, col)

        # Check if already discovered (with proximity tolerance for position drift)
        # If we discover an extractor within 3 cells of an existing one, it's likely the same
        for extractor in state.discovery.extractors[resource_type]:
            dist = abs(extractor.position[0] - pos[0]) + abs(extractor.position[1] - pos[1])

            if dist == 0:
                # Exact match - just update state
                if state.current_obs is not None:
                    self._update_extractor_state(extractor, state.current_obs, obs_location)
                    extractor.last_seen_step = state.step_count
                return
            elif dist <= 3:
                # Nearby extractor - likely same one, position drifted
                # Update state (cooldown, remaining_uses, etc.)
                if state.current_obs is not None:
                    self._update_extractor_state(extractor, state.current_obs, obs_location)
                    extractor.last_seen_step = state.step_count

                # POSITION CORRECTION: If consistently seen at a different position,
                # the original position was likely wrong. Update after N observations.
                if dist > 0:
                    # Track observations at this alternate position
                    extractor.alternate_position_counts[pos] = extractor.alternate_position_counts.get(pos, 0) + 1
                    obs_count = extractor.alternate_position_counts[pos]

                    if obs_count >= 3:
                        # Seen 3+ times at new position - update to it
                        old_pos = extractor.position
                        extractor.position = pos
                        extractor.alternate_position_counts.clear()
                        self._logger.warning(
                            f"  POSITION CORRECTION: Updating {resource_type} extractor "
                            f"from {old_pos} to {pos} (seen {obs_count}x at new position)"
                        )
                        # Also update any claims that reference the old position
                        if old_pos in state.resource_claims:
                            claim = state.resource_claims[old_pos]
                            del state.resource_claims[old_pos]
                            claim.extractor_position = pos
                            state.resource_claims[pos] = claim
                            self._logger.info(f"  CLAIM UPDATE: Moved claim from {old_pos} to {pos}")
                    else:
                        self._logger.debug(
                            f"  🔧 DEDUP: Matched {resource_type} extractor at {pos} "
                            f"to existing at {extractor.position} (drift: {dist}, obs_count={obs_count}/3)"
                        )
                return

        # New extractor - discover it
        extractor = ExtractorInfo(
            position=pos,
            resource_type=resource_type,
            last_seen_step=state.step_count,
            times_used=0,
        )

        # Read extractor state from observation
        if state.current_obs is not None:
            self._update_extractor_state(extractor, state.current_obs, obs_location)

        DiscoveryStateManager.add_extractor(state.discovery, resource_type, extractor)

        # SCARCITY DETECTION: Update after discovering new extractor
        self._update_scarcity_tracking(state)

        self._logger.info(
            f"  DISCOVER: Found {resource_type} extractor at {pos} "
            f"(cooldown={extractor.cooldown_remaining}, "
            f"clipped={extractor.clipped}, "
            f"remaining_uses={extractor.remaining_uses})"
        )

    def _update_extractor_state(
        self,
        extractor: ExtractorInfo,
        obs: AgentObservation,
        obs_location: tuple[int, int],
    ):
        """Update extractor state from observation tokens.

        Args:
            extractor: Extractor info to update
            obs: Current observation
            obs_location: Location in observation where extractor is
        """
        if obs is None:
            return

        # Scan all tokens at this location to find state features
        for tok in obs.tokens:
            if tok.location != obs_location:
                continue

            feature_name = tok.feature.name

            if feature_name == "cooldown_remaining":
                extractor.cooldown_remaining = tok.value
            elif feature_name == "clipped":
                extractor.clipped = bool(tok.value)
            elif feature_name == "remaining_uses":
                extractor.remaining_uses = tok.value

    def discover_heart_recipe(self, state: HarvestState, obs: AgentObservation, tag_names: dict[int, str]):
        """Discover heart crafting recipe from assembler.

        Scans observation for assembler and reads its protocol to learn
        the heart recipe.

        Args:
            state: Agent state
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        # Only log first few times to avoid spam
        if state.step_count <= 10:
            recipe = state.discovery.heart_recipe
            self._logger.info(f"  RECIPE: discover_heart_recipe at step {state.step_count}, recipe={recipe}")

        if state.discovery.heart_recipe is not None:
            return  # Already know the recipe

        if not obs.tokens:
            self._logger.debug(f"  RECIPE: No tokens in observation (step {state.step_count})")
            return

        assembler_count = 0
        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()

            if "assembler" in tag_name:
                assembler_count += 1
                # Read protocol from assembler token
                recipe = self._read_protocol_from_token(tok)

                self._logger.info(
                    f"  RECIPE: Found assembler token at step {state.step_count}, "
                    f"read protocol: {recipe}, has_heart={recipe.get('heart', 0) > 0 if recipe else False}"
                )

                if recipe and recipe.get("heart", 0) > 0:
                    # Remove energy from recipe (not gatherable)
                    recipe.pop("energy", None)

                    # Validate recipe
                    if self._is_valid_recipe(recipe):
                        DiscoveryStateManager.set_heart_recipe(state.discovery, recipe)
                        self._logger.info(f"  DISCOVER: Learned heart recipe: {recipe}")
                        return
                    else:
                        self._logger.warning(f"  RECIPE: Invalid recipe (no gatherable resources): {recipe}")

        if assembler_count == 0:
            self._logger.debug(f"  RECIPE: No assembler tokens found at step {state.step_count}")

    def _read_protocol_from_token(self, token) -> dict[str, int]:
        """Read crafting protocol from assembler token.

        Args:
            token: Assembler token

        Returns:
            Recipe as dict of {resource: amount}
        """
        recipe = {}

        # DEBUG: Log all feature values to see what's available
        all_features = [fv.feature.name for fv in token.feature_values]
        self._logger.info(
            f"  RECIPE: Token has {len(token.feature_values)} features: {all_features[:20]}"
        )  # Limit to first 20

        for feature_value in token.feature_values:
            feature_name = feature_value.feature.name

            # Protocol outputs tell us what it produces
            if feature_name.startswith(FeatureNames.PROTOCOL_OUTPUT_PREFIX):
                resource = feature_name.replace(FeatureNames.PROTOCOL_OUTPUT_PREFIX, "")
                amount = feature_value.value
                if amount > 0:
                    recipe[resource] = amount
                    self._logger.info(f"  RECIPE: {FeatureNames.PROTOCOL_OUTPUT_PREFIX}{resource} = {amount}")

        return recipe

    def _is_valid_recipe(self, recipe: dict[str, int]) -> bool:
        """Check if recipe is valid (requires gatherable resources).

        Args:
            recipe: Recipe to validate

        Returns:
            True if recipe is valid
        """
        gatherable_resources = {"carbon", "oxygen", "germanium", "silicon"}

        # Must require at least one gatherable resource
        for resource in gatherable_resources:
            if recipe.get(resource, 0) > 0:
                return True

        return False

    def _update_scarcity_tracking(self, state: HarvestState):
        """Detect and track scarce resources (≤2 extractors).

        Scarcity detection helps prioritize rare resources and enables
        opportunistic gathering when passing by scarce extractors.

        Args:
            state: Agent state to update
        """
        # Count extractors by resource type
        resource_counts = {
            "carbon": len(state.discovery.extractors.get("carbon", [])),
            "oxygen": len(state.discovery.extractors.get("oxygen", [])),
            "germanium": len(state.discovery.extractors.get("germanium", [])),
            "silicon": len(state.discovery.extractors.get("silicon", [])),
        }

        # Mark resources with ≤2 extractors as scarce
        new_scarce_set = {r for r, count in resource_counts.items() if 0 < count <= 2}
        newly_scarce = DiscoveryStateManager.update_scarce_resources(state.discovery, new_scarce_set)

        # Log newly detected scarcity
        if newly_scarce:
            self._logger.info(
                f"  ⚠️  SCARCITY DETECTED: {', '.join(newly_scarce)} "
                f"(counts: {', '.join(f'{r}={resource_counts[r]}' for r in newly_scarce)})"
            )
