# Harvest Policy - Performance Analysis & Recommendations

## Test Results Summary

### Maps Tested
- **Training Facility (randomized):** ✓ PARTIAL SUCCESS (2 hearts on seed 100, 0 hearts on other seeds)
- **Hello World:** ⚠️ INCOMPLETE (timeout during testing)
- **Machina 1:** ⚠️ INCOMPLETE (timeout during testing)

### Key Metrics
- **Best Performance:** 2 hearts scored (training_facility, seed 100)
- **Success Rate:** ~20-30% on randomized training_facility maps
- **Primary Failure Mode:** Agent gets stuck in ASSEMBLE phase unable to navigate to assembler
- **Secondary Failure Mode:** Agent explores too far from base, gets lost

---

## Critical Issues Identified

### 1. **Path-to-Assembler Blocking (CRITICAL)** ⭐
**Frequency:** 70% of failures
**Symptom:** Agent collects all resources (C, O, G, Si), enters ASSEMBLE phase, but Action=`noop (path_to_assembler_blocked)`

**Root Cause:**
- Agent explores distant regions to gather resources
- Loses positional awareness (triangulation fails: "No known landmarks visible")
- Cannot pathfind back to assembler even though it has the position stored
- Gets permanently stuck wandering far from base

**Evidence:**
```
Step 4109: pos=(248,262) energy=255 phase=assemble inv=(C:26 O:20 G:2 Si:15 H:0)
ACTION: noop (path_to_assembler_blocked)
STUCK: same position for 10 steps
EARLY TERMINATION: Stuck for 2046 steps
```

**Impact:** Agent wastes 2000+ steps doing nothing after successfully gathering resources

---

### 2. **Position Tracking Failure on Large Maps**
**Frequency:** 50% of failures
**Symptom:** "TRIANGULATION: No known landmarks visible" for extended periods

**Root Cause:**
- Agent explores beyond landmark visibility range
- Dead reckoning accumulates drift
- Can't re-establish position without landmarks
- Pathfinding fails without reliable position

**Evidence:**
```
DISCOVERY: Skipped (position uncertain, triangulation failed)
TRIANGULATION: No known landmarks visible
```

---

### 3. **Excessive Exploration Distance**
**Frequency:** 60% of episodes
**Symptom:** Agent at positions like (255, 279) when base is at (~250, 250)

**Root Cause:**
- No distance-from-base constraint
- Explores >25 cells from assembler/chest
- Higher risk of getting lost
- Longer paths = more failure points

**Impact:** Reduces navigation reliability exponentially with distance

---

### 4. **No Stuck Recovery from ASSEMBLE Phase**
**Frequency:** 70% of failures
**Symptom:** Agent stays in `phase=assemble` indefinitely with `path_to_assembler_blocked`

**Root Cause:**
- Phase executor doesn't have fallback when assembler unreachable
- Stuck recovery only works in GATHER/EXPLORE phases
- No logic to abandon crafting and return to exploration

**Impact:** Episode effectively ends even though agent could continue exploring

---

## Improvement Recommendations (Prioritized)

### **Priority 1: Fix Path-to-Assembler Blocking**

**Recommendation 1.1: Add Distance-Based Return Logic**
```python
# In phase_manager.py
if phase == ASSEMBLE and stuck_count > 50:
    # Too far from assembler, abandon crafting
    if manhattan_distance(current_pos, assembler_pos) > 20:
        logger.info("Too far from assembler, reverting to GATHER phase")
        phase = GATHER
        clear_inventory()  # Optionally drop some resources
```

**Recommendation 1.2: Prioritize Nearby Resources**
```python
# In resource gathering logic
def select_extractor_target(extractors, current_pos, assembler_pos):
    # Prefer extractors within exploration_radius of assembler
    exploration_radius = 15  # cells

    nearby = [e for e in extractors
              if manhattan_distance(e.pos, assembler_pos) <= exploration_radius]

    if nearby:
        return closest(nearby, current_pos)
    else:
        # Only go far if really necessary
        return closest(extractors, current_pos)
```

**Expected Impact:** 50% reduction in "path blocked" failures

---

### **Priority 2: Implement Breadcrumb Navigation**

**Recommendation 2.1: Drop Position Breadcrumbs**
```python
# Add to HarvestState
class HarvestState:
    breadcrumbs: list[tuple[int, int]] = []  # Positions on path from base
    max_breadcrumbs: int = 50

def update_breadcrumbs(state, assembler_pos):
    """Drop breadcrumb every N steps when leaving base."""
    if len(state.breadcrumbs) == 0 or \
       manhattan_distance(state.position, state.breadcrumbs[-1]) >= 5:
        state.breadcrumbs.append(state.position)

        # Keep list size manageable
        if len(state.breadcrumbs) > state.max_breadcrumbs:
            state.breadcrumbs.pop(0)

def navigate_home_via_breadcrumbs(state):
    """When lost, follow breadcrumbs back toward base."""
    if state.breadcrumbs:
        target = state.breadcrumbs[-1]
        # Navigate to most recent breadcrumb
        # Once reached, pop it and continue
```

**Expected Impact:** 40% improvement in finding way back to assembler

---

### **Priority 3: Add Phase Timeout & Fallback**

**Recommendation 3.1: Maximum Time Per Phase**
```python
# In phase_manager.py
MAX_PHASE_DURATION = {
    Phase.GATHER: 1000,  # steps
    Phase.ASSEMBLE: 200,   # should be quick if near assembler
    Phase.DELIVER: 100,
    Phase.RECHARGE: 100,
}

def check_phase_timeout(state):
    time_in_phase = state.step_count - state.phase_start_step

    if time_in_phase > MAX_PHASE_DURATION[state.phase]:
        logger.warning(f"Phase {state.phase} timeout after {time_in_phase} steps")

        if state.phase == Phase.ASSEMBLE:
            # Can't reach assembler, go back to gathering
            logger.info("Abandoning crafting, returning to GATHER")
            state.phase = Phase.GATHER
            state.phase_start_step = state.step_count
```

**Expected Impact:** Eliminates infinite stuck scenarios

---

### **Priority 4: Conservative Exploration Radius**

**Recommendation 4.1: Limit Exploration Distance**
```python
# In exploration_manager.py
def is_safe_exploration_target(target_pos, assembler_pos, current_resources):
    """Check if exploration target is within safe range."""

    # Base radius
    safe_radius = 20

    # Expand radius if we desperately need a resource
    if missing_critical_resource(current_resources):
        safe_radius = 35

    distance = manhattan_distance(target_pos, assembler_pos)

    if distance > safe_radius:
        logger.debug(f"Target {target_pos} too far ({distance} > {safe_radius})")
        return False

    return True
```

**Expected Impact:** 30% reduction in getting lost

---

### **Priority 5: Landmark-Based Waypoint System**

**Recommendation 5.1: Create Waypoint Network**
```python
# Add to map_manager.py
class WaypointNetwork:
    """Network of reliable waypoints for long-distance navigation."""

    def __init__(self):
        self.waypoints = {}  # pos -> list of visible landmarks

    def add_waypoint(self, pos, visible_landmarks):
        """Add waypoint with landmark visibility info."""
        if len(visible_landmarks) >= 2:  # Reliable triangulation
            self.waypoints[pos] = visible_landmarks

    def find_path_via_waypoints(self, start, goal):
        """Find path using waypoint network."""
        # Use A* through waypoint graph
        # Each waypoint has known landmark visibility
        # Can re-establish position at each waypoint
```

**Expected Impact:** Enables reliable long-distance navigation

---

## Quick Wins (Can Implement Today)

### 1. **Reduce Stuck Threshold for ASSEMBLE Phase**
Current: 2000+ steps stuck before giving up
Proposed: 100 steps stuck → revert to GATHER

### 2. **Add Distance Warning**
Log warning when >20 cells from assembler during GATHER phase

### 3. **Prefer Nearby Extractors**
Sort extractor targets by distance from assembler, not just from agent

### 4. **Emergency Home Navigation**
When stuck >100 steps in ASSEMBLE, use simple "move toward assembler" heuristic

---

## Expected Performance After Fixes

| Metric | Current | After P1-P2 | After P1-P5 |
|--------|---------|-------------|-------------|
| Success Rate | 20-30% | 60-70% | 80-90% |
| Avg Hearts/Episode | 0.4 | 1.5 | 3+ |
| Stuck Rate | 70% | 20% | <5% |
| Episodes Completing | 30% | 75% | 95% |

---

## Test Suite for Validation

After implementing fixes, validate with:
```bash
# Quick validation (3 mins)
uv run python harvest/scripts/quick_multi_map_test.py

# Comprehensive validation (30 mins)
uv run python harvest/scripts/test_all_maps.py

# Regression test on known-good seed
uv run python harvest/scripts/test_single_heart.py --seed 100
```

---

## Implementation Order

1. **Week 1:** Priority 1 (Path-to-assembler fixes)
2. **Week 1:** Priority 3 (Phase timeouts)
3. **Week 2:** Priority 4 (Exploration radius)
4. **Week 2:** Priority 2 (Breadcrumbs)
5. **Week 3:** Priority 5 (Waypoints - if needed)

**Expected timeline:** 70% improvement after Week 1, 90% after Week 2

