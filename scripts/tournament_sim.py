#!/usr/bin/env python3
"""
Tournament Runner V2 Simulation

Simulates evolutionary tournament dynamics matching the spec pseudocode exactly.
Policies have true values [0,1], team score = sum of member values + noise.
"""

import math
import random
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable


@dataclass
class Policy:
    id: int
    true_value: float
    created_at: int
    health: int = 100
    cull_count: int = 0
    retired_at: int | None = None


@dataclass
class Team:
    id: int
    policies: list[int]
    strength_mean: float = 0.0
    strength_M2: float = 0.0
    strength_stddev: float = float("inf")
    match_count: int = 0
    in_flight_count: int = 0
    culled_at: int | None = None
    created_at: int = 0


class TournamentSim:
    def __init__(
        self,
        cull_teams_above_count: int = 50,
        create_teams_below_count: int = 55,
        team_size: int = 8,
        mutation_rate: float = 0.1,
        untested_mutation_bias: float = 0.5,
        temperature: float = 1.0,
        cullable_after_num_matches: int = 3,
        max_outstanding: int = 20,
        cull_health_penalty: int = 10,
        reproduce_health_bonus: int = 5,
        retire_grace_cull_count: int = 3,
        max_health: int = 100,
        score_fn: Callable[[Team], float] | None = None,
    ):
        self.cull_teams_above_count = cull_teams_above_count
        self.create_teams_below_count = create_teams_below_count
        self.team_size = team_size
        self.mutation_rate = mutation_rate
        self.untested_mutation_bias = untested_mutation_bias
        self.temperature = temperature
        self.cullable_after_num_matches = cullable_after_num_matches
        self.max_outstanding = max_outstanding
        self.cull_health_penalty = cull_health_penalty
        self.reproduce_health_bonus = reproduce_health_bonus
        self.retire_grace_cull_count = retire_grace_cull_count
        self.max_health = max_health
        self._custom_score_fn = score_fn

        self.policies: dict[int, Policy] = {}
        self.teams: dict[int, Team] = {}
        self.next_policy_id = 0
        self.next_team_id = 0
        self.tick = 0

        self.history: dict[str, list] = {
            "tick": [],
            "num_policies": [],
            "num_teams": [],
            "avg_strength": [],
            "best_strength": [],
            "avg_true_value": [],
            "best_true_value": [],
            "avg_policy_value": [],
            "policy_representation": [],
        }

    def score_fn(self, team: Team) -> float:
        if self._custom_score_fn:
            return self._custom_score_fn(team)
        true_value = sum(self.policies[pid].true_value for pid in team.policies)
        return true_value + random.gauss(0, 0.5)

    # === Core functions matching spec pseudocode ===

    def alive_teams(self) -> list[Team]:
        return [t for t in self.teams.values() if t.culled_at is None]

    def sample_team(self) -> Team:
        alive = self.alive_teams()

        # Prefer teams with no in-flight matches
        idle = [t for t in alive if t.in_flight_count == 0]
        pool = idle if idle else alive

        # Among the pool, prioritize uncertain teams
        uncertain = [t for t in pool if t.match_count < self.cullable_after_num_matches]
        if uncertain:
            return random.choice(uncertain)

        # No uncertain teams - sample proportional to uncertainty (strength_stddev)
        weights = [t.strength_stddev if t.strength_stddev != float("inf") else 1.0 for t in pool]
        if sum(weights) == 0:
            return random.choice(pool)
        return random.choices(pool, weights=weights, k=1)[0]

    def softmax_select(self, teams: list[Team], k: int = 2) -> list[Team]:
        strengths = [t.strength_mean / self.temperature for t in teams]
        max_s = max(strengths)
        exp_s = [math.exp(s - max_s) for s in strengths]
        total = sum(exp_s)
        probs = [e / total for e in exp_s]
        return random.choices(teams, weights=probs, k=k)

    def get_num_completed_matches(self, team: Team) -> int:
        return team.match_count

    def get_eligible_policies(self) -> list[int]:
        return [p.id for p in self.policies.values() if p.retired_at is None]

    def policies_in_any_team(self) -> set[int]:
        result = set()
        for team in self.alive_teams():
            result.update(team.policies)
        return result

    def crossover_and_mutate(self, parent_a: Team, parent_b: Team) -> Team:
        eligible = self.get_eligible_policies()
        in_teams = self.policies_in_any_team()
        untested = [p for p in eligible if p not in in_teams]

        child_policies = []
        for i in range(self.team_size):
            if random.random() < self.mutation_rate:
                # Mutation: replace with new policy (biased toward untested)
                if untested and random.random() < self.untested_mutation_bias:
                    child_policies.append(random.choice(untested))
                else:
                    child_policies.append(random.choice(eligible))
            else:
                # Crossover: pick from either parent
                child_policies.append(random.choice([parent_a.policies[i], parent_b.policies[i]]))

        return self.create_team(child_policies)

    def create_team(self, policy_ids: list[int]) -> Team:
        tid = self.next_team_id
        self.next_team_id += 1
        team = Team(id=tid, policies=policy_ids, created_at=self.tick)
        self.teams[tid] = team
        return team

    # === Simulation helpers ===

    def add_policy(self, true_value: float | None = None) -> int:
        pid = self.next_policy_id
        self.next_policy_id += 1
        if true_value is None:
            true_value = random.random()
        self.policies[pid] = Policy(id=pid, true_value=true_value, created_at=self.tick)
        return pid

    def get_true_team_value(self, team: Team) -> float:
        return sum(self.policies[pid].true_value for pid in team.policies)

    def random_team(self) -> Team:
        eligible = self.get_eligible_policies()
        policy_ids = [random.choice(eligible) for _ in range(self.team_size)]
        return self.create_team(policy_ids)

    def initialize(self, num_initial_policies: int = 100):
        for _ in range(num_initial_policies):
            self.add_policy()

        for _ in range(self.cull_teams_above_count):
            self.random_team()

    # === Main loop (matches spec) ===

    def step(self, new_policies: int = 3):
        self.tick += 1

        # Add new policies (simulates user submissions)
        for _ in range(new_policies):
            self.add_policy()

        # 1. Schedule matches up to max_outstanding
        # (In simulation, we run them immediately)
        matches_to_run: list[Team] = []
        while len(matches_to_run) < self.max_outstanding:
            alive = self.alive_teams()
            if not alive:
                break
            team = self.sample_team()
            team.in_flight_count += 1
            matches_to_run.append(team)

        # 2. Process completed matches (Welford's online algorithm for mean and variance)
        for team in matches_to_run:
            score = self.score_fn(team)
            team.match_count += 1
            delta = score - team.strength_mean
            team.strength_mean += delta / team.match_count
            delta2 = score - team.strength_mean
            team.strength_M2 += delta * delta2
            if team.match_count > 0:
                team.strength_stddev = math.sqrt(team.strength_M2 / team.match_count)
            else:
                team.strength_stddev = float("inf")
            team.in_flight_count -= 1

        # 3. Reproduce up to create_teams_below_count
        alive = self.alive_teams()
        while len(alive) < self.create_teams_below_count:
            if len(alive) < 2:
                # Need at least 2 teams to reproduce
                self.random_team()
            else:
                parents = self.softmax_select(alive, k=2)
                # Health bonus for being selected as parent
                for parent in parents:
                    for pid in parent.policies:
                        policy = self.policies[pid]
                        policy.health = min(self.max_health, policy.health + self.reproduce_health_bonus)
                child = self.crossover_and_mutate(parents[0], parents[1])
                child.strength_mean = 0
                child.strength_M2 = 0
                child.strength_stddev = float("inf")
                child.match_count = 0
            alive = self.alive_teams()

        # 4. Cull down to cull_teams_above_count (only when eligible count exceeds threshold)
        eligible = [t for t in alive if t.match_count >= self.cullable_after_num_matches]
        while len(eligible) > self.cull_teams_above_count:
            weakest = min(eligible, key=lambda t: t.strength_mean)
            weakest.culled_at = self.tick
            # Health penalty for policies in culled team
            for pid in weakest.policies:
                policy = self.policies[pid]
                policy.cull_count += 1
                if policy.cull_count >= self.retire_grace_cull_count:
                    policy.health -= self.cull_health_penalty
                    if policy.health <= 0 and policy.retired_at is None:
                        policy.retired_at = self.tick
            eligible = [t for t in self.alive_teams() if t.match_count >= self.cullable_after_num_matches]

        self.record_stats()

    def record_stats(self):
        alive = self.alive_teams()
        if not alive:
            return

        # Only include teams with matches for strength stats
        with_matches = [t for t in alive if t.match_count > 0]

        strengths = [t.strength_mean for t in with_matches] if with_matches else [0]
        true_values = [self.get_true_team_value(t) for t in alive]

        policy_counts: dict[int, int] = defaultdict(int)
        for team in alive:
            for pid in team.policies:
                policy_counts[pid] += 1

        total_slots = sum(policy_counts.values())
        avg_policy_value = (
            sum(self.policies[pid].true_value * count for pid, count in policy_counts.items()) / total_slots
            if total_slots > 0
            else 0
        )

        self.history["tick"].append(self.tick)
        self.history["num_policies"].append(len(self.policies))
        self.history["num_teams"].append(len(alive))
        self.history["avg_strength"].append(sum(strengths) / len(strengths))
        self.history["best_strength"].append(max(strengths))
        self.history["avg_true_value"].append(sum(true_values) / len(true_values))
        self.history["best_true_value"].append(max(true_values))
        self.history["avg_policy_value"].append(avg_policy_value)
        self.history["policy_representation"].append(len(policy_counts))

    def run(self, ticks: int = 100, new_policies_per_tick: int = 3):
        self.record_stats()
        for _ in range(ticks):
            self.step(new_policies=new_policies_per_tick)

    def plot(self):
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        _, axes = plt.subplots(2, 2, figsize=(14, 10))

        ax = axes[0, 0]
        ax.plot(self.history["tick"], self.history["avg_strength"], label="Avg Strength", alpha=0.8)
        ax.plot(self.history["tick"], self.history["best_strength"], label="Best Strength", alpha=0.8)
        ax.set_xlabel("Tick")
        ax.set_ylabel("Strength Estimate")
        ax.set_title("Team Strength Estimates Over Time")
        ax.legend()
        ax.grid(True, alpha=0.3)

        ax = axes[0, 1]
        ax.plot(self.history["tick"], self.history["avg_true_value"], label="Avg True Value", alpha=0.8)
        ax.plot(self.history["tick"], self.history["best_true_value"], label="Best True Value", alpha=0.8)
        expected_random = self.team_size * 0.5
        ax.axhline(
            y=expected_random, color="gray", linestyle="--", label=f"E[random] ({expected_random:.1f})", alpha=0.5
        )
        ax.axhline(y=self.team_size * 1.0, color="green", linestyle="--", label=f"E[max] ({self.team_size})", alpha=0.5)
        ax.set_xlabel("Tick")
        ax.set_ylabel("True Team Value")
        ax.set_title("Actual Team Quality Over Time")
        ax.legend()
        ax.grid(True, alpha=0.3)

        ax = axes[1, 0]
        ax.plot(self.history["tick"], self.history["num_policies"], label="Total Policies", alpha=0.8)
        ax.plot(self.history["tick"], self.history["policy_representation"], label="Policies in Teams", alpha=0.8)
        ax.set_xlabel("Tick")
        ax.set_ylabel("Count")
        ax.set_title("Policy Pool vs Representation in Teams")
        ax.legend()
        ax.grid(True, alpha=0.3)

        ax = axes[1, 1]
        ax.plot(
            self.history["tick"], self.history["avg_policy_value"], label="Avg Policy Value", alpha=0.8, color="purple"
        )
        ax.axhline(y=0.5, color="gray", linestyle="--", label="Random (0.5)", alpha=0.5)
        ax.set_xlabel("Tick")
        ax.set_ylabel("Average Policy True Value")
        ax.set_title("Quality of Policies in Teams")
        ax.legend()
        ax.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig("/Users/nishadsingh/repos/m1/scripts/tournament_sim.png", dpi=150)
        print("\nPlot saved to scripts/tournament_sim.png")

    def get_retired_policies(self) -> list[Policy]:
        return [p for p in self.policies.values() if p.retired_at is not None]

    def print_summary(self):
        alive = self.alive_teams()
        retired = self.get_retired_policies()
        print(f"\n=== Tournament Summary after {self.tick} ticks ===")
        print(f"Total policies created: {len(self.policies)}")
        print(f"Retired policies: {len(retired)}")
        print(f"Active teams: {len(alive)}")

        policy_counts: dict[int, int] = defaultdict(int)
        for team in alive:
            for pid in team.policies:
                policy_counts[pid] += 1

        top_policies = sorted(policy_counts.items(), key=lambda x: -x[1])[:10]
        print("\nTop 10 most represented policies:")
        for pid, count in top_policies:
            p = self.policies[pid]
            share = count / (len(alive) * self.team_size)
            print(
                f"  Policy {pid}: value={p.true_value:.3f}, in {count} slots ({share:.1%}), created tick {p.created_at}"
            )

        top_teams = sorted(alive, key=lambda t: t.strength_mean, reverse=True)[:5]
        print("\nTop 5 teams by strength:")
        for team in top_teams:
            true_val = self.get_true_team_value(team)
            print(
                f"  Team {team.id}: mean={team.strength_mean:.2f}, stddev={team.strength_stddev:.2f}, "
                f"true={true_val:.2f}, n={team.match_count}"
            )


if __name__ == "__main__":
    random.seed(42)
    sim = TournamentSim(
        cull_teams_above_count=50,
        create_teams_below_count=55,
        team_size=8,
        mutation_rate=0.1,
        untested_mutation_bias=0.5,
        temperature=1.0,
        cullable_after_num_matches=3,
        max_outstanding=20,
    )
    sim.initialize(num_initial_policies=50)
    sim.run(ticks=100, new_policies_per_tick=3)
    sim.print_summary()
    sim.plot()
