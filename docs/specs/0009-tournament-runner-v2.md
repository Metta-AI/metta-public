# Tournament Runner V2

> **Status:** Draft **Author:** Nishad **Created:** 2026-01-17

## Summary

Evolutionary tournament system where persistent teams of policies compete, replicate via crossover/mutation, and a
policy's success is measured by its share of surviving descendants.

## Problem

V1 evaluated policies via exhaustive pairwise matches. This doesn't scale and doesn't answer the question users actually
care about: "Is my policy good enough that it would be selected for teams in the long run?"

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

- Real-time tournaments (async batched is fine)
- Specific latency targets
- Per-episode detailed metrics (junctions, equipment, spatial distribution) - requires mettagrid C++ changes, separate
  project

## Design

### Core Concepts

**Policy**: A trained model checkpoint. Has optional `parent_policy_id` for lineage tracking.

**Team**: A persistent grouping of 8 policies. Teams have ancestry via crossover.

**Tournament**: A population of teams that evolves over generations. Configures selection pressure, mutation rates, etc.

### Tournament Loop

Each generation:

1. **Immigration**: Create immigrant teams containing newly qualified policies
2. **Match scheduling**: Sample teams to play episodes
3. **Match execution**: Run episodes, collect team scores
4. **Strength estimation**: Update latent strength estimates per team using observed scores
5. **Selection**: Sample teams to reproduce using `softmax(strength_estimate)`
6. **Reproduction**: Create child teams via crossover and mutation
7. **Culling**: Remove lowest-performing teams to maintain population size

### Selection Mechanism

Teams are selected for reproduction with probability proportional to `softmax(strength_estimate / temperature)`.

Strength estimates are latent variables updated from observed episode scores (see Open Questions for details). This
avoids needing exhaustive evaluation - we can estimate relative strength from sampled episodes.

### Reproduction: Crossover + Mutation

**Crossover**: Two parent teams → child team. For each slot, randomly pick policy from parent A or parent B.

```
Parent A: [p1, p2, p3, p4, p5, p6, p7, p8]
Parent B: [q1, q2, q3, q4, q5, q6, q7, q8]
Child:    [p1, q2, p3, q4, q5, p6, q7, p8]  (random selection per slot)
```

**Mutation**: With probability `mutation_rate`, replace a slot with a randomly sampled policy from the eligible pool
(qualified and non-retired policies only).

### Immigration

New policies are submitted continuously and need a way to enter the tournament. When a policy qualifies:

1. It enters the "untested pool" - qualified but not yet on any team
2. Each generation, create N "immigrant teams" by random sampling from the full policy pool, with at least one slot
   guaranteed to come from the untested pool
3. Immigrant teams enter the population and compete normally
4. Once a policy is on at least one team, it leaves the untested pool

This ensures new policies get tested without destabilizing the evolutionary signal. The `immigration_rate` config
controls how many immigrant teams are created per generation (e.g., 5 out of 100 population = 5%).

Alternative: bias mutation to preferentially draw from untested policies (e.g., 50% chance mutation picks from untested
pool if non-empty, else picks from general pool).

### Qualification Gate

Before entering the competition pool, policies must pass qualification (similar to V1):

1. Self-play matches to verify basic competence
2. Threshold score required
3. Failed policies cannot be selected for teams

Eventually this will be replaced by the same tests run by cogames diagnose, but with possible map seed variation.

### Scoring: Share of Final Teams

A policy's tournament score = (count of final teams containing this policy) / (total final teams × 8)

This directly measures evolutionary fitness: did other policies "want" to team with you?

Policies can participate in multiple tournaments simultaneously; scores are computed per-tournament.

## Data Model

```
Policy
  id, user_id, name, uri, parent_policy_id?, created_at
  → versions[] (via parent chain), teams[]

Tournament
  id, name, config, status, created_at
  config: { population_size, generations, mutation_rate, immigration_rate, temperature }
  → teams[], generations[]

Team
  id, tournament_id, generation_created, alive, strength_estimate, created_at
  → members[], parent_teams[], child_teams[], matches[]

TeamMember
  id, team_id, policy_id, slot_index

TeamLineage
  id, parent_team_id, child_team_id, lineage_type (crossover|mutation)

Generation
  id, tournament_id, generation_number, created_at, completed_at
  → matches[]

Match
  id, tournament_id, generation_id, team_id, job_id, map_seed, status, score, created_at, completed_at

QualificationResult
  id, policy_id, tournament_id, passed, avg_score, attempts, created_at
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
- `generations`: 50
- `mutation_rate`: 0.1
- `immigration_rate`: 0.05 (5 immigrant teams per generation)
- `selection_temperature`: 1.0
- `matches_per_generation`: 50

Each generation cycle:

1. Create up to 5 immigrant teams if untested policies exist (each has 1+ untested policy, rest random)
2. Sample 50 teams to play episodes (uniform selection, replacement allowed)
3. Execute episodes (using existing job infrastructure)
4. Update strength estimates using EMA: `strength = 0.3 * score + 0.7 * old_strength`
5. Select top 50% by strength estimate
6. Reproduce to fill back to 100 teams
7. Repeat

### Initial Population

On tournament start:

1. Query all qualified policies
2. Create initial teams by random sampling from policy pool
3. All teams start with `strength_estimate = 0`

### Dashboard Data Queries

```
cogames fetch stats policy=ID
  → all matches, all teams, aggregate scores, lineage tree

cogames fetch stats policy=ID tournament=ID
  → matches/teams/scores scoped to tournament

cogames fetch stats team=ID
  → team's match history, phylogenetic tree (parent teams)

cogames fetch replays policy=ID tournament=ID team=ID
  → episode replay URIs matching filters
```

## Migration from V1

V1 concepts map to V2:

- Season → Tournament
- Pool → (eliminated, single tournament population)
- PoolPlayer → TeamMember
- Match → Match (similar)
- Qualification pool → QualificationResult

V1 can coexist during transition. New tournaments use V2, existing beta season continues on V1.

## Open Questions

### Max copies of same policy per team

With 8 slots, how many can be filled by the same policy?

**Proposal**: Max 2 copies. Forces team diversity and tests whether a policy cooperates well with others, not just
itself. Also prevents a single dominant policy from crowding out the gene pool.

### Strength estimation

Teams aren't pitted against each other - they play episodes and receive collective scores. So Elo doesn't apply.

**Proposal**: Use Bayesian estimation of latent team strength from observed scores.

- Each team has a latent strength `μ` (mean) and uncertainty `σ`
- After a match with score `s`, update: `μ_new = (μ * n + s) / (n + 1)`, `σ_new = σ / sqrt(n + 1)` (simplified)
- Selection uses `softmax(μ / temperature)`
- New teams inherit strength prior from parent teams (average of parents' `μ`, reset `σ` to initial uncertainty)

Alternative (simpler): Exponential moving average of scores. `strength = α * latest_score + (1 - α) * old_strength` with
α = 0.3. New teams start at population mean.

### Map seed variation

Map seeds affect outcomes (some maps favor certain strategies). Varying seeds adds noise; fixed seeds may overfit.

**Proposal**: Use a fixed pool of 10 canonical map seeds. Each match randomly selects from this pool. This provides
variety without unlimited noise, and allows for some map-specific adaptation without overfitting to a single map.

## Future Improvements

- **Multi-trial episodes**: Run episodes with multiple trials where policies can observe and adapt to
  teammates/opponents. Only the final trial (or weighted average favoring later trials) counts toward score. This
  rewards policies that can learn and coordinate in-context. (TODO: requires episode format changes)
