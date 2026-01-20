# Tournament Runner V2

> **Status:** Draft **Author:** Nishad **Created:** 2026-01-17

## Summary

Evolutionary tournament system with persistent teams.

## Problem

The v1 Tournament Spec evaluated policies via exhaustive pairwise matches. This doesn't scale and doesn't answer a bunch
of interesting questions about which teams perform best.

## Solution

**Evolutionary tournament**: Teams are persistent groupings of policies. After matches, winning teams reproduce
(crossover + mutation) while losing teams die off. A policy's score is its share of final team memberships - if your
policy is in 30% of surviving teams, you're doing well.

**Policy lineage**: Users can declare parent relationships between policy versions. Stats aggregate across lineages for
meaningful comparison between v1→v2→v3 progressions.

## Goals

- Evolutionary pressure selects for policies that work well in teams
- Winning metric (share of final teams) reflects real value
- Policy lineage tracking for version progression
- Dashboard can show phylogenetic trees, lineage stats, team history
- cogames CLI supports `cogames fetch replays|stats policy=ID tournament=ID team=ID`

## Non-goals

- Specific latency targets
- Per-episode detailed metrics

## Design

### Main Loop

The tournament runs continuously as an event-driven system. No discrete generations - teams are born and die as episode
results stream in.

```python
# 1. Team sampling and match dispatching
while outstanding_matches() < max_outstanding:
    team = sample_team()
    schedule_match(team)

# 2. Process completed matches (Welford's online algorithm for mean and variance)
for match in get_team_matches(status=complete, stats_processed=False):
    team = match.team
    n = get_num_completed_matches(team)
    delta = match.score - team.strength_mean
    team.strength_mean += delta / n
    delta2 = match.score - team.strength_mean
    team.strength_M2 += delta * delta2
    team.strength_stddev = sqrt(team.strength_M2 / n)
    match.stats_processed = True

# 3. Reproduce up to create_teams_below_count
alive = alive_teams()
while len(alive) < create_teams_below_count:
    parent_a, parent_b = softmax_select(alive, temperature)
    # Health bonus for being selected as parent
    for policy_id in parent_a.policies + parent_b.policies:
        policies[policy_id].health = min(max_health, policies[policy_id].health + reproduce_health_bonus)
    child = crossover_and_mutate(parent_a, parent_b)
    child.strength_mean = 0
    child.strength_M2 = 0
    child.strength_stddev = inf
    alive = alive_teams()

# 4. Cull down to cull_teams_above_count (only when eligible count exceeds threshold)
eligible = [t for t in alive if get_num_completed_matches(t) >= cullable_after_num_matches]
while len(eligible) > cull_teams_above_count:
    weakest = min(eligible, key=lambda t: t.strength_mean)
    weakest.culled_at = now()
    # Health penalty for policies in culled team
    for policy_id in weakest.policies:
        policy = policies[policy_id]
        policy.cull_count += 1
        if policy.cull_count >= retire_grace_cull_count:
            policy.health -= cull_health_penalty
            if policy.health <= 0:
                policy.retired_at = now()
    eligible = [t for t in alive_teams() if get_num_completed_matches(t) >= cullable_after_num_matches]
```

### Team sampling and match dispatching

Prefer idle teams (no in-flight matches). Among those, prioritize uncertain teams (few matches) with uniform sampling.
Otherwise sample proportional to `strength_stddev` to reduce uncertainty where it matters most.

```python
def sample_team():
    alive = alive_teams()

    # Prefer teams with no in-flight matches
    idle = [t for t in alive if t.in_flight_count == 0]
    pool = idle if idle else alive

    # Among the pool, prioritize uncertain teams
    uncertain = [t for t in pool if get_num_completed_matches(t) < cullable_after_num_matches]
    if uncertain:
        return random.choice(uncertain)

    # No uncertain teams - sample proportional to uncertainty (strength_stddev)
    weights = [t.strength_stddev for t in pool]
    return random.choices(pool, weights=weights, k=1)[0]
```

### Selection and Reproduction

Teams selected for reproduction via `softmax(strength_mean / temperature)`. Child inherits slots from parents via
crossover, with mutation introducing new policies (biased toward untested ones).

```python
def softmax_select(teams, temperature, k=2):
    strengths = [t.strength_mean / temperature for t in teams]
    max_s = max(strengths)
    exp_s = [exp(s - max_s) for s in strengths]
    total = sum(exp_s)
    probs = [e / total for e in exp_s]
    return random.choices(teams, weights=probs, k=k)

def crossover_and_mutate(parent_a, parent_b):
    eligible = get_eligible_policies()  # qualified and non-retired
    in_teams = policies_in_any_team()
    untested = [p for p in eligible if p not in in_teams]

    child_policies = []
    for i in range(team_size):
        if random.random() < mutation_rate:
            # Mutation: replace with new policy (biased toward untested)
            if untested and random.random() < untested_mutation_bias:
                child_policies.append(random.choice(untested))
            else:
                child_policies.append(random.choice(eligible))
        else:
            # Crossover: pick from either parent
            child_policies.append(random.choice([parent_a.policies[i], parent_b.policies[i]]))

    return create_team(child_policies)
```

### Culling and Policy Retirement

Teams with fewer than `cullable_after_num_matches` are protected. Among eligible teams, cull the one with lowest
`strength_mean`. Teams may be culled even with matches in flight; results still get recorded for historical accuracy.

Policies have `health` that decays on team culls (after a grace period) and recovers on reproduction. When health
reaches 0, the policy is auto-retired.

### Qualification Gate

Before entering the competition pool, policies must pass qualification:

1. Self-play matches to verify basic competence
2. Threshold score required
3. Failed policies cannot be selected for teams

### Scoring

A policy's tournament score = (count of final teams containing this policy) / (total final teams × team_size)

### Policy Lineage

Policies can declare `parent_policy_id` on upload. This is purely metadata for dashboard rendering (aggregated lineage
stats, sibling comparisons). Lineage does NOT affect tournament mechanics.

## Data Model

```
Policy
  id, user_id, name, uri, parent_policy_id?, health, cull_count, retired_at?, created_at

Tournament
  id, name, config, status, created_at

Team
  id, tournament_id, culled_at?, strength_mean, strength_M2, strength_stddev, created_at
  → members[], parent_team_ids[]

TeamMember
  id, team_id, policy_id, slot_index

TeamMatch
  id, tournament_id, team_id, job_id, map_seed, status, score, stats_processed, created_at, completed_at?
```

## Implementation: Beta Team Tournament

Configuration:

| Parameter                    | Value | Description                                                     |
| ---------------------------- | ----- | --------------------------------------------------------------- |
| `cull_teams_above_count`     | 50    | Cull down to this                                               |
| `create_teams_below_count`   | 55    | Create up to this                                               |
| `team_size`                  | 8     | Fixed                                                           |
| `max_outstanding`            | 20    | Max concurrent matches                                          |
| `mutation_rate`              | 0.1   |                                                                 |
| `untested_mutation_bias`     | 0.5   | Probability mutation draws from untested pool                   |
| `cullable_after_num_matches` | 3     | Teams need this many matches before eligible for culling        |
| `selection_temperature`      | 1.0   |                                                                 |
| `cull_health_penalty`        | 10    | Health lost per cull after grace period                         |
| `reproduce_health_bonus`     | 5     | Health gained when team is selected as parent                   |
| `retire_grace_cull_count`    | 3     | Policies must be in this many culled teams before health decays |
| `max_health`                 | 100   | Maximum health (and initial health for new policies)            |

### Initial Population

1. Query all qualified policies (all start with `health = 100`, `cull_count = 0`)
2. Create `cull_teams_above_count` teams by random sampling from policy pool
3. All teams start with `strength_mean = 0`

### Dashboard Data Queries

```
cogames fetch stats policy=ID
  → all matches, all teams, aggregate scores, lineage tree

cogames fetch stats policy=ID tournament=ID
  → scoped to tournament

cogames fetch stats team=ID
  → team match history, parent teams

cogames fetch replays policy=ID tournament=ID team=ID
  → episode replay URIs
```

## Open Questions

### Max copies of same policy per team

With 8 slots, how many can be filled by the same policy? Proposal: max 2 copies.

### Duplicate policies and version gaming

Users could submit many copies of the same policy. Options:

- **Prefer newer versions**: When mutating, bias toward more recent policies in a lineage
- **Auto-deprecate on new version**: When user uploads v2 with parent=v1, auto-retire v1
- **Lineage-aware limits**: Max N copies of policies from the same lineage per team
- **Do nothing**: Let the evolutionary process sort it out

### Map seed variation

Varying seeds adds noise; fixed seeds may overfit. Proposal: fixed pool of 10 canonical map seeds, randomly selected per
match.

### Per-submitter caps

Do we want limits on policies per user to avoid spam? Options: hard cap (e.g., 10 active policies), rate limit (e.g., 5
per day), or rely on qualification gate + retirement to naturally limit.

### Failed matches

How to handle matches that crash (due to buggy user policy, or one that crashes when it thinks it is doing poorly)?
Options:

- **Penalize team**: Count as low score, accelerating cull
- **Retry with backoff**: Retry N times, then penalize
- **Quarantine policy**: If policy causes multiple crashes, auto-retire it
- **Ignore**: Don't update team stats, reschedule different team

### Mutation bias: untested vs uncertain

Currently mutation biases toward "untested" policies (not in any team). Should we instead bias toward "uncertain"
policies (in few teams, or teams with few matches)? Options:

- **Binary untested**: Current approach - policy is either in a team or not
- **Weighted by team count**: Prefer policies in fewer teams (inverse of team count)
- **Weighted by exposure**: Prefer policies with fewer total matches across all their teams
- **Combined**: Untested first, then uncertain among tested

## Future Improvements

- **Multi-trial episodes**: Run episodes with multiple trials where policies can observe and adapt to
  teammates/opponents. Only the final trial counts toward score. Rewards in-context learning.
