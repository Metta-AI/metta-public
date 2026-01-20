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

### Continuous Tournament Loop

The tournament runs continuously as an event-driven system. No discrete generations - teams are born and die as results
stream in.

```
Loop:
  1. Schedule matches: If outstanding_matches < max_outstanding, sample a team and schedule a match
  2. On match completion: Update that team's strength estimate
  3. Cull: If population > target AND eligible teams exist, cull the weakest eligible team
  4. Reproduce: If population < target, select parents and create one child
```

**Match sampling**: Prioritize uncertain teams. If any team has `n < min_matches`, sample uniformly from that pool.
Otherwise sample uniformly from all alive teams. This ensures newborns get tested quickly.

This ensures:

- Always making progress (no waiting for batch completion)
- Strength updates happen immediately as results arrive
- Population stays near target size
- Newborns reach cull-eligibility quickly

### Qualification Gate

Before entering the competition pool, policies must pass qualification (similar to V1):

1. Self-play matches to verify basic competence
2. Threshold score required
3. Failed policies cannot be selected for teams

Eventually this will be replaced by the same tests run by cogames diagnose, but with possible map seed variation.

### Selection Mechanism

Teams are selected for reproduction with probability proportional to `softmax(strength_estimate / temperature)`.

Strength estimates are latent variables updated from observed episode scores (see Open Questions for details).

### Reproduction: Crossover + Mutation

**Crossover**: Two parent teams → child team. For each slot, randomly pick policy from parent A or parent B.

**Mutation**: With probability `mutation_rate`, replace a slot with a randomly sampled policy from the eligible pool
(qualified and non-retired policies only).

We bias mutation to preferentially draw from untested policies (e.g., 50% chance mutation picks from set of qualified
policies on no teams, else picks from general pool).

### Culling

When population exceeds target, cull one team at a time:

1. Teams with fewer than `min_matches` are protected (need enough data before judging)
2. Among eligible teams (n ≥ min_matches), cull the one with lowest strength μ

### Scoring: Share of Final Teams

A policy's tournament score = (count of final teams containing this policy) / (total final teams × 8)

This directly measures evolutionary fitness: did other policies "want" to team with you?

Policies can participate in multiple tournaments simultaneously; scores are computed per-tournament.

## Data Model

```
Policy
  id, user_id, name, uri, parent_policy_id?, retired_at?, created_at

Tournament
  id, name, config, status, created_at
  config: { population_size, max_outstanding, mutation_rate, untested_mutation_bias, min_matches, temperature }

Team
  id, tournament_id, culled_at?, strength_μ, match_count, created_at
  → members[], parent_team_ids[]

TeamMember
  id, team_id, policy_id, slot_index

Match
  id, tournament_id, team_id, job_id, map_seed, status, score, created_at, completed_at?
```

### Policy Lineage

Policies can declare `parent_policy_id` on upload. This is purely metadata for dashboard rendering:

- When viewing policy v3 (where v3→v2→v1), show aggregated stats across entire lineage
- "Lineage score" = combined performance of all versions
- "Sibling" policies = same parent, different children

Lineage does NOT affect tournament mechanics. If user wants to "retire" a policy version, they mark it as retired
(cannot be selected for mutation into new teams, but existing teams keep it).

## Implementation: Beta Team Tournament

### BetaTeamTournamentRunner

Configuration:

- `population_size`: 100 teams
- `team_size`: 8 (fixed)
- `max_outstanding`: 10 (max concurrent matches)
- `mutation_rate`: 0.1
- `untested_mutation_bias`: 0.5 (probability mutation draws from untested pool)
- `min_matches`: 3 (teams need this many matches before eligible for culling)
- `selection_temperature`: 1.0

### Main Loop

```python
alive_teams = lambda: [t for t in teams if t.culled_at is None]

def sample_team():
    alive = alive_teams()
    uncertain = [t for t in alive if t.match_count < min_matches]
    if uncertain:
        return random.choice(uncertain)
    return random.choice(alive)

# 1. Schedule matches up to max_outstanding
while outstanding_matches() < max_outstanding:
    team = sample_team()
    schedule_match(team)

# 2. Process completed matches
for match in get_completed_matches():
    team = match.team
    team.strength_μ = (team.strength_μ * team.match_count + match.score) / (team.match_count + 1)
    team.match_count += 1

# 3. Cull if over population
alive = alive_teams()
while len(alive) > population_size:
    eligible = [t for t in alive if t.match_count >= min_matches]
    if not eligible:
        break
    weakest = min(eligible, key=lambda t: t.strength_μ)
    weakest.culled_at = now()
    alive = alive_teams()

# 4. Reproduce if under population
alive = alive_teams()
while len(alive) < population_size:
    parent_a, parent_b = softmax_select(alive, temperature)
    child = crossover_and_mutate(parent_a, parent_b)
    child.strength_μ = 0
    child.match_count = 0
```

### Initial Population

On tournament start:

1. Query all qualified policies
2. Create `population_size` teams by random sampling from policy pool
3. All teams start with `μ = 0`, `n = 0`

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

With 8 slots, how many can be filled by the same policy?

Proposal: max 2 copies

### Duplicate policies and version gaming

Users could submit many copies of the same policy (or trivially different versions). If one becomes dominant, final
teams could be filled with copies of essentially the same policy, even if they have different version IDs.

Options:

- **Prefer newer versions**: When mutating, bias toward more recent policies in a lineage
- **Auto-deprecate on new version**: When user uploads v2 with parent=v1, auto-retire v1 (risky if v2 is worse)
- **Lineage-aware limits**: Max N copies of policies from the same lineage per team
- **Do nothing**: Let the evolutionary process sort it out - if copies are truly identical, no harm

### Map seed variation

Map seeds affect outcomes (some maps favor certain strategies). Varying seeds adds noise; fixed seeds may overfit.

**Proposal**: Use a fixed pool of 10 canonical map seeds. Each match randomly selects from this pool. This provides
variety without unlimited noise, and allows for some map-specific adaptation without overfitting to a single map.

## Future Improvements

- **Multi-trial episodes**: Run episodes with multiple trials where policies can observe and adapt to
  teammates/opponents. Only the final trial (or weighted average favoring later trials) counts toward score. This
  rewards policies that can learn and coordinate in-context. (TODO: requires episode format changes)
