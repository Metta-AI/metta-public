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

### Tournament Loop

Each generation:

1. **Match scheduling**: Sample teams to play episodes
2. **Match execution**: Run episodes, collect team scores
3. **Strength estimation**: Update strength estimates per team using observed scores
4. **Selection**: Sample teams to reproduce using `softmax(strength_estimate)`
5. **Reproduction**: Create child teams via crossover and mutation
6. **Culling**: Remove lowest-performing teams to maintain population size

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

Teams with fewer than `min_matches` (default 3) are protected from culling - they need enough data before we judge them.

Among eligible teams (those with ≥ min_matches), cull the bottom 50% by strength estimate μ.

### Scoring: Share of Final Teams

A policy's tournament score = (count of final teams containing this policy) / (total final teams × 8)

This directly measures evolutionary fitness: did other policies "want" to team with you?

Policies can participate in multiple tournaments simultaneously; scores are computed per-tournament.

## Data Model

```
Policy
  id, user_id, name, uri, parent_policy_id?, retired, created_at

Tournament
  id, name, config, status, created_at
  config: { population_size, mutation_rate, untested_mutation_bias, min_matches, temperature }

Team
  id, tournament_id, generation_created, alive, strength_μ, match_count, created_at
  → members[], parent_team_ids[]

TeamMember
  id, team_id, policy_id, slot_index

Match
  id, tournament_id, generation, team_id, job_id, map_seed, status, score, created_at

QualificationResult
  id, policy_id, passed, avg_score, attempts, created_at
```

### Policy Lineage

Policies can declare `parent_policy_id` on upload. This is purely metadata for dashboard rendering:

- When viewing policy v3 (where v3→v2→v1), show aggregated stats across entire lineage
- "Lineage score" = combined performance of all versions
- "Sibling" policies = same parent, different children

Lineage does NOT affect tournament mechanics. If user wants to "retire" a policy version, they mark it as retired
(cannot be selected for mutation into new teams, but existing teams keep it).

## Implementation: Alpha Tournament

### AlphaTournamentRunner

Configuration:

- `population_size`: 100 teams
- `team_size`: 8 (fixed)
- `mutation_rate`: 0.1
- `untested_mutation_bias`: 0.5 (probability mutation draws from untested pool)
- `min_matches`: 3 (teams need this many matches before eligible for culling)
- `selection_temperature`: 1.0
- `matches_per_generation`: 50

Each generation cycle:

1. Sample 50 teams to play episodes (uniform random selection)
2. Execute episodes, collect scores
3. Update strength estimates: `μ = (μ * n + score) / (n + 1)`, increment match count `n`
4. Cull bottom 50% of teams with `n ≥ 3` (protected newborns survive)
5. Select parents via softmax(μ), reproduce via crossover + mutation to fill back to 100 teams
6. Newborn teams start with `μ = 0`, `n = 0` (no inheritance)

### Initial Population

On tournament start:

1. Query all qualified policies
2. Create initial teams by random sampling from policy pool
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
