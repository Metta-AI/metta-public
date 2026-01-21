#!/usr/bin/env python3
"""
Tournament Runner V2 Real-time Visualization - Poker Hands

Extends TournamentSim with visualization-specific features:
- Policies are playing cards (rank 2-A, suit hearts/diamonds/clubs/spades)
- Team = 5-card poker hand
- Score = poker hand rank (high card=0, pair=100, ..., royal flush=900)
- Real-time matplotlib visualization
"""

import math
import random

import matplotlib

matplotlib.use("macosx")
from dataclasses import dataclass

import matplotlib.patches as patches
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from tournament_sim import Team, TournamentSim

SUITS = ["hearts", "diamonds", "clubs", "spades"]
SUIT_SYMBOLS = {"hearts": "\u2665", "diamonds": "\u2666", "clubs": "\u2663", "spades": "\u2660"}
SUIT_COLORS = {"hearts": "red", "diamonds": "red", "clubs": "black", "spades": "black"}
RANKS = list(range(2, 15))  # 2-14 (14=Ace)
RANK_NAMES = {
    2: "2",
    3: "3",
    4: "4",
    5: "5",
    6: "6",
    7: "7",
    8: "8",
    9: "9",
    10: "10",
    11: "J",
    12: "Q",
    13: "K",
    14: "A",
}


@dataclass
class VizPolicy:
    id: int
    rank: int
    suit: str
    created_at: float

    def card_str(self) -> str:
        return f"{RANK_NAMES[self.rank]}{SUIT_SYMBOLS[self.suit]}"


def evaluate_poker_hand(cards: list[VizPolicy]) -> tuple[int, list[int]]:
    """Evaluate a 5-card poker hand. Returns (hand_rank, tiebreakers).

    Hand ranks:
    0 = High card
    1 = One pair
    2 = Two pair
    3 = Three of a kind
    4 = Straight
    5 = Flush
    6 = Full house
    7 = Four of a kind
    8 = Straight flush
    9 = Royal flush
    """
    if len(cards) != 5:
        ranks = sorted([c.rank for c in cards], reverse=True)
        return (0, ranks)

    ranks = sorted([c.rank for c in cards], reverse=True)
    suits = [c.suit for c in cards]

    is_flush = len(set(suits)) == 1

    # Check for straight (including A-2-3-4-5 wheel)
    sorted_ranks = sorted(set(ranks))
    is_straight = False
    high_card = ranks[0]
    if len(sorted_ranks) == 5:
        if sorted_ranks[-1] - sorted_ranks[0] == 4:
            is_straight = True
            high_card = sorted_ranks[-1]
        elif sorted_ranks == [2, 3, 4, 5, 14]:  # Wheel
            is_straight = True
            high_card = 5

    rank_counts = {}
    for r in ranks:
        rank_counts[r] = rank_counts.get(r, 0) + 1

    counts = sorted(rank_counts.values(), reverse=True)

    # Royal flush
    if is_flush and is_straight and high_card == 14 and 10 in ranks:
        return (9, [14])

    # Straight flush
    if is_flush and is_straight:
        return (8, [high_card])

    # Four of a kind
    if counts == [4, 1]:
        quad_rank = [r for r, c in rank_counts.items() if c == 4][0]
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (7, [quad_rank, kicker])

    # Full house
    if counts == [3, 2]:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        return (6, [trip_rank, pair_rank])

    # Flush
    if is_flush:
        return (5, ranks)

    # Straight
    if is_straight:
        return (4, [high_card])

    # Three of a kind
    if counts == [3, 1, 1]:
        trip_rank = [r for r, c in rank_counts.items() if c == 3][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (3, [trip_rank] + kickers)

    # Two pair
    if counts == [2, 2, 1]:
        pairs = sorted([r for r, c in rank_counts.items() if c == 2], reverse=True)
        kicker = [r for r, c in rank_counts.items() if c == 1][0]
        return (2, pairs + [kicker])

    # One pair
    if counts == [2, 1, 1, 1]:
        pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
        kickers = sorted([r for r, c in rank_counts.items() if c == 1], reverse=True)
        return (1, [pair_rank] + kickers)

    # High card
    return (0, ranks)


@dataclass
class Match:
    id: int
    team_id: int
    scheduled_at: float
    completed_at: float | None = None
    score: float | None = None


class TournamentViz(TournamentSim):
    def __init__(
        self,
        cull_teams_above_count: int = 20,
        create_teams_below_count: int = 23,
        team_size: int = 5,
        max_outstanding: int = 3,
        mutation_rate: float = 0.15,
        untested_mutation_bias: float = 0.5,
        cullable_after_num_matches: int = 3,
        temperature: float = 1.0,
        match_duration: float = 0.5,
        cull_health_penalty: int = 10,
        reproduce_health_bonus: int = 5,
        retire_grace_cull_count: int = 3,
        max_health: int = 100,
    ):
        super().__init__(
            cull_teams_above_count=cull_teams_above_count,
            create_teams_below_count=create_teams_below_count,
            team_size=team_size,
            mutation_rate=mutation_rate,
            untested_mutation_bias=untested_mutation_bias,
            temperature=temperature,
            cullable_after_num_matches=cullable_after_num_matches,
            max_outstanding=max_outstanding,
            cull_health_penalty=cull_health_penalty,
            reproduce_health_bonus=reproduce_health_bonus,
            retire_grace_cull_count=retire_grace_cull_count,
            max_health=max_health,
        )
        self.match_duration = match_duration

        # Override policies with viz-specific ones
        self.viz_policies: dict[int, VizPolicy] = {}
        self.matches: list[Match] = []
        self.next_match_id = 0
        self.sim_time = 0.0
        self.step_count = 0

        self.events: list[tuple[float, str, str]] = []

    def log_event(self, event_type: str, description: str):
        self.events.append((self.sim_time, event_type, description))

    def add_policy(self, true_value: float | None = None) -> int:
        pid = super().add_policy(true_value)
        policy = VizPolicy(
            id=pid,
            rank=random.choice(RANKS),
            suit=random.choice(SUITS),
            created_at=self.sim_time,
        )
        self.viz_policies[pid] = policy
        self.log_event("policy", f"New policy #{pid}: {policy.card_str()}")
        return pid

    def score_fn(self, team: Team) -> float:
        cards = [self.viz_policies[pid] for pid in team.policies]
        hand_rank, tiebreakers = evaluate_poker_hand(cards)
        # Convert to a single score: hand_rank dominates, tiebreakers add precision
        score = hand_rank * 100
        for i, tb in enumerate(tiebreakers[:5]):
            score += tb / (15 ** (i + 1))  # Normalize tiebreakers
        noise = random.gauss(0, 0.1)  # Small noise
        return score + noise

    def crossover_and_mutate(self, parent_a: Team, parent_b: Team) -> Team:
        child = super().crossover_and_mutate(parent_a, parent_b)
        self.log_event("birth", f"Team #{child.id} born from #{parent_a.id} x #{parent_b.id}")
        return child

    def outstanding_matches(self) -> list[Match]:
        return [m for m in self.matches if m.completed_at is None]

    def step(self, new_policies: int = 1):
        self.step_count += 1
        self.sim_time += 0.1

        # Maybe add a new policy
        if random.random() < 0.1:
            self.add_policy()

        # 1. Schedule matches up to max_outstanding
        while len(self.outstanding_matches()) < self.max_outstanding:
            alive = self.alive_teams()
            if not alive:
                break
            team = self.sample_team()
            team.in_flight_count += 1
            match = Match(
                id=self.next_match_id,
                team_id=team.id,
                scheduled_at=self.sim_time,
            )
            self.next_match_id += 1
            self.matches.append(match)

        # 2. Process completed matches (Welford's online algorithm)
        for match in self.outstanding_matches():
            if self.sim_time - match.scheduled_at >= self.match_duration:
                team = self.teams[match.team_id]
                score = self.score_fn(team)
                match.score = score
                match.completed_at = self.sim_time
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
            weakest.culled_at = int(self.sim_time)
            # Health penalty for policies in culled team
            for pid in weakest.policies:
                policy = self.policies[pid]
                policy.cull_count += 1
                if policy.cull_count >= self.retire_grace_cull_count:
                    policy.health -= self.cull_health_penalty
                    if policy.health <= 0 and policy.retired_at is None:
                        policy.retired_at = int(self.sim_time)
            max_strength = max(t.strength_mean for t in eligible)
            self.log_event(
                "cull",
                f"Team #{weakest.id} culled (mean={weakest.strength_mean:.1f}, "
                f"max={max_strength:.1f}, n={weakest.match_count})",
            )
            eligible = [t for t in self.alive_teams() if t.match_count >= self.cullable_after_num_matches]

        # Record stats
        alive = self.alive_teams()
        tested = [t for t in alive if t.match_count > 0]
        if tested:
            strengths = [t.strength_mean for t in tested]
            self.history["tick"].append(self.sim_time)
            self.history["avg_strength"].append(sum(strengths) / len(strengths))
            self.history["best_strength"].append(max(strengths))


class Visualizer:
    def __init__(self, tournament: TournamentViz):
        self.tournament = tournament
        self.fig, self.axes = plt.subplots(2, 2, figsize=(14, 10))
        self.fig.suptitle("Tournament Runner V2 - Poker Hands", fontsize=14)

    def draw_teams(self, ax):
        ax.clear()
        ax.set_xlim(-0.5, 12)
        ax.set_ylim(-0.5, 10)
        ax.set_aspect("equal")
        ax.set_title("Poker Hands (sorted by strength, green = newborn)")
        ax.axis("off")

        alive = self.tournament.alive_teams()
        alive.sort(key=lambda t: t.strength_mean, reverse=True)

        cols = 5
        for i, team in enumerate(alive[:20]):
            row = i // cols
            col = i % cols
            base_x = col * 2.4
            base_y = 8.5 - row * 2.4

            is_newborn = team.match_count < self.tournament.cullable_after_num_matches
            is_recent_birth = self.tournament.sim_time - team.created_at < 1.0

            if is_recent_birth:
                facecolor = "lightgreen"
                edgecolor = "green"
                linewidth = 3
            elif is_newborn:
                facecolor = "lightyellow"
                edgecolor = "orange"
                linewidth = 1
            else:
                facecolor = "lightgray"
                edgecolor = "black"
                linewidth = 1

            rect = patches.FancyBboxPatch(
                (base_x - 0.2, base_y - 0.9),
                2.0,
                1.8,
                boxstyle="round,pad=0.05",
                facecolor=facecolor,
                edgecolor=edgecolor,
                linewidth=linewidth,
                alpha=0.7,
            )
            ax.add_patch(rect)

            for j, pid in enumerate(team.policies):
                policy = self.tournament.viz_policies[pid]
                px = base_x + 0.2 + (j % 3) * 0.55
                py = base_y + 0.25 + (j // 3) * 0.45
                is_new_policy = self.tournament.sim_time - policy.created_at < 2.0
                fontweight = "bold" if is_new_policy else "normal"
                card_color = SUIT_COLORS[policy.suit]
                ax.text(
                    px,
                    py,
                    policy.card_str(),
                    fontsize=7,
                    ha="center",
                    va="center",
                    color=card_color,
                    fontweight=fontweight,
                    zorder=10,
                )

            ax.text(base_x + 0.8, base_y - 0.55, f"#{team.id}", ha="center", fontsize=7, fontweight="bold")
            ax.text(
                base_x + 0.8,
                base_y - 0.75,
                f"mean={team.strength_mean:.1f} n={team.match_count}",
                ha="center",
                fontsize=6,
                color="dimgray",
            )

    def draw_policy_pool(self, ax):
        ax.clear()
        ax.set_title("Top Cards by Hand Count")

        policy_team_counts: dict[int, int] = {pid: 0 for pid in self.tournament.viz_policies}
        for team in self.tournament.alive_teams():
            for pid in team.policies:
                policy_team_counts[pid] += 1

        sorted_policies = sorted(policy_team_counts.items(), key=lambda x: -x[1])[:15]

        if sorted_policies:
            pids = [p[0] for p in sorted_policies]
            counts = [p[1] for p in sorted_policies]
            colors = [SUIT_COLORS[self.tournament.viz_policies[pid].suit] for pid in pids]
            labels = [f"#{pid} {self.tournament.viz_policies[pid].card_str()}" for pid in pids]

            y_pos = range(len(sorted_policies))
            bars = ax.barh(y_pos, counts, color=colors, edgecolor="black", alpha=0.5)

            for i, pid in enumerate(pids):
                if self.tournament.sim_time - self.tournament.viz_policies[pid].created_at < 2.0:
                    bars[i].set_edgecolor("white")
                    bars[i].set_linewidth(3)

            ax.set_yticks(y_pos)
            ax.set_yticklabels(labels, fontsize=8)
            ax.set_xlabel("# Teams")
            ax.invert_yaxis()

        in_teams = self.tournament.policies_in_any_team()
        untested = len(self.tournament.viz_policies) - len(in_teams)
        total = len(self.tournament.viz_policies)
        retired = len(self.tournament.get_retired_policies())
        ax.text(
            0.95,
            0.02,
            f"Total: {total}  Untested: {untested}  Retired: {retired}",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=9,
            bbox=dict(boxstyle="round", facecolor="lightyellow", alpha=0.8),
        )

    def draw_strength_history(self, ax):
        ax.clear()
        ax.set_title("Team Strength Over Time (thin = individual teams)")

        for team in self.tournament.teams.values():
            team_matches = [
                m
                for m in self.tournament.matches
                if m.team_id == team.id and m.completed_at is not None and m.score is not None
            ]
            if len(team_matches) >= 2:
                team_matches.sort(key=lambda m: m.completed_at or 0)
                times = [m.completed_at for m in team_matches]
                scores = [m.score for m in team_matches]
                running_avg = []
                total = 0.0
                for i, s in enumerate(scores):
                    total += s  # type: ignore
                    running_avg.append(total / (i + 1))

                alpha = 0.3 if team.culled_at else 0.6
                ax.plot(times, running_avg, linewidth=0.8, alpha=alpha, linestyle="--", color="gray")
                # Green dot at birth (first point)
                ax.scatter([times[0]], [running_avg[0]], color="green", s=15, zorder=5, alpha=alpha)
                # Red dot at cull (last point) if culled
                if team.culled_at:
                    ax.scatter([times[-1]], [running_avg[-1]], color="red", s=15, zorder=5, alpha=0.7)

        if self.tournament.history["tick"]:
            times = self.tournament.history["tick"]
            ax.plot(times, self.tournament.history["avg_strength"], label="Avg mean", color="blue", linewidth=2)
            ax.plot(times, self.tournament.history["best_strength"], label="Best mean", color="green", linewidth=2)

            # Poker hand scoring: hand_rank * 100 + tiebreakers
            # High card = 0, One pair = 100, Two pair = 200, Three of a kind = 300, etc.
            ax.axhline(y=0, color="red", linestyle=":", alpha=0.5, label="High card (0)")
            ax.axhline(y=100, color="orange", linestyle=":", alpha=0.5, label="Pair (100)")
            ax.axhline(y=200, color="blue", linestyle=":", alpha=0.5, label="Two pair (200)")
            ax.axhline(y=600, color="purple", linestyle=":", alpha=0.5, label="Full house (600)")

            ax.legend(loc="lower right", fontsize=8)
            ax.set_xlabel("Time")
            ax.set_ylabel("Strength")
            ax.grid(True, alpha=0.3)

    def draw_stats(self, ax):
        ax.clear()
        ax.axis("off")
        ax.set_title("Stats & Event Log")

        alive = self.tournament.alive_teams()
        outstanding = self.tournament.outstanding_matches()

        stats_text = f"""Step: {self.tournament.step_count}  Time: {self.tournament.sim_time:.1f}
Policies: {len(self.tournament.viz_policies)}  Teams: {len(alive)}  In-flight: {len(outstanding)}"""
        ax.text(
            0.05, 0.95, stats_text, transform=ax.transAxes, fontsize=9, verticalalignment="top", fontfamily="monospace"
        )

        recent_events = [e for e in self.tournament.events if e[0] > self.tournament.sim_time - 5][-12:]
        event_colors = {
            "policy": "blue",
            "birth": "green",
            "mutation": "orange",
            "cull": "red",
        }

        y_pos = 0.75
        for time, event_type, description in reversed(recent_events):
            age = self.tournament.sim_time - time
            alpha = max(0.3, 1.0 - age / 5)
            color = event_colors.get(event_type, "black")
            symbol = {"policy": "+", "birth": ".", "mutation": "~", "cull": "x"}.get(event_type, "-")
            ax.text(
                0.05,
                y_pos,
                f"{symbol} {description}",
                transform=ax.transAxes,
                fontsize=8,
                color=color,
                alpha=alpha,
                verticalalignment="top",
            )
            y_pos -= 0.06

    def update(self, _frame):
        self.tournament.step()
        self.draw_teams(self.axes[0, 0])
        self.draw_policy_pool(self.axes[0, 1])
        self.draw_strength_history(self.axes[1, 0])
        self.draw_stats(self.axes[1, 1])
        self.fig.tight_layout()
        return []

    def run(self):
        self.anim = FuncAnimation(self.fig, self.update, frames=None, interval=100, blit=False, cache_frame_data=False)
        plt.show()


if __name__ == "__main__":
    random.seed(42)
    tournament = TournamentViz(
        cull_teams_above_count=20,
        create_teams_below_count=23,
        team_size=5,  # 5-card poker hands
        max_outstanding=23,
        mutation_rate=0.15,
        untested_mutation_bias=0.5,
        cullable_after_num_matches=3,
        temperature=1.0,
    )
    tournament.initialize(num_initial_policies=52)  # Full deck

    viz = Visualizer(tournament)
    viz.run()
