"""Monte Carlo Localization (Particle Filter) for grid-based agent positioning.

This module implements a particle filter for robust position tracking in a grid world
with sparse landmark observations. The filter maintains a probability distribution
over possible agent positions, gracefully handling:
- Dead reckoning drift accumulation
- Sparse/noisy sensor observations
- Ambiguous situations with multiple hypotheses

References:
- Thrun et al., "Probabilistic Robotics" (2005)
- Fox et al., "Monte Carlo Localization" (1999)
"""

from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .map import MapManager


@dataclass(frozen=True)
class Position:
    """Grid position with row and column coordinates.

    Supports tuple-like indexing for backward compatibility:
    - pos[0] returns row
    - pos[1] returns col
    """

    row: int
    col: int

    def __getitem__(self, index: int) -> int:
        """Allow tuple-like indexing: pos[0] = row, pos[1] = col."""
        if index == 0:
            return self.row
        elif index == 1:
            return self.col
        else:
            raise IndexError(f"Position index out of range: {index}")

    def __iter__(self):
        """Allow tuple unpacking: row, col = pos."""
        yield self.row
        yield self.col


@dataclass(frozen=True)
class LandmarkObservation:
    """Observation of a landmark with its position and distance."""

    landmark_pos: Position
    observed_distance: int


class Particle:
    """A single hypothesis about agent position.

    Attributes:
        row: Grid row position
        col: Grid column position
        weight: Probability weight (likelihood of being correct position)
    """

    __slots__ = ["row", "col", "weight"]

    def __init__(self, row: int, col: int, weight: float = 1.0):
        self.row = row
        self.col = col
        self.weight = weight


class ParticleFilterLocalizer:
    """Monte Carlo Localization for grid-based agent positioning.

    Maintains a cloud of particles (position hypotheses) and updates them
    based on motion commands and sensor observations. Position estimate is
    the weighted average of the particle cloud.

    Algorithm:
    1. PREDICT: Move particles according to motion command + noise
    2. UPDATE: Reweight particles based on sensor observations
    3. RESAMPLE: Keep likely particles, discard unlikely ones
    4. ESTIMATE: Position = weighted mean of particles
    """

    def __init__(
        self,
        num_particles: int = 100,
        motion_noise_std: float = 0.3,
        sensor_noise_std: float = 2.0,
        logger=None,
        rng=None,
    ):
        """Initialize particle filter.

        Args:
            num_particles: Number of particles to maintain
            motion_noise_std: Standard deviation of motion noise (cells)
            sensor_noise_std: Standard deviation of sensor noise (cells)
            logger: Optional logger for debugging
            rng: Random number generator for deterministic behavior
        """
        self.num_particles = num_particles
        self.motion_noise_std = motion_noise_std
        self.sensor_noise_std = sensor_noise_std
        self._logger = logger if logger is not None else logging.getLogger("ParticleFilterLocalizer")
        self._rng = rng if rng is not None else random.Random()

        self.particles: list[Particle] = []
        self.initialized = False

        # Track convergence
        self.effective_particles: float = float(num_particles)
        self.uncertainty = float("inf")

    def initialize(
        self,
        initial_pos: Position,
        map_height: int,
        map_width: int,
        uncertainty_radius: int = 5,
    ) -> None:
        """Initialize particle cloud around initial position.

        Args:
            initial_pos: Initial position estimate
            map_height: Map height for bounds checking
            map_width: Map width for bounds checking
            uncertainty_radius: Spread particles within this radius
        """
        self.particles = []
        init_row, init_col = initial_pos.row, initial_pos.col

        for _ in range(self.num_particles):
            # Sample position from uniform distribution around initial
            r_offset = self._rng.randint(-uncertainty_radius, uncertainty_radius)
            c_offset = self._rng.randint(-uncertainty_radius, uncertainty_radius)

            r = max(0, min(init_row + r_offset, map_height - 1))
            c = max(0, min(init_col + c_offset, map_width - 1))

            weight = 1.0 / self.num_particles
            self.particles.append(Particle(r, c, weight))

        self.initialized = True
        self._update_statistics()

        self._logger.info(
            f"  PARTICLE FILTER: Initialized {self.num_particles} particles "
            f"around {initial_pos} (radius={uncertainty_radius})"
        )

    def reset_to_position(self, row: int, col: int, radius: int = 2) -> None:
        """Reset particle cloud to cluster around a known position.

        Use this when external localization (triangulation) gives a confident
        position that disagrees with the particle filter. This prevents the
        particle filter from drifting away from the true position.

        Args:
            row: Known row position
            col: Known column position
            radius: Spread particles within this radius (default 2 for tight clustering)
        """
        if not self.initialized or not self.particles:
            return

        # Re-cluster all particles around the known position
        for particle in self.particles:
            r_offset = self._rng.randint(-radius, radius)
            c_offset = self._rng.randint(-radius, radius)

            particle.row = row + r_offset
            particle.col = col + c_offset
            particle.weight = 1.0 / self.num_particles

        self._update_statistics()

    def predict(
        self,
        action_delta: tuple[int, int],
        map_height: int,
        map_width: int,
        map_manager: MapManager | None = None,
    ) -> None:
        """Prediction step: move particles according to motion model.

        Applies action to all particles with added noise to model uncertainty
        in dead reckoning. Particles that would hit walls are penalized.

        Args:
            action_delta: (dr, dc) movement vector
            map_height: Map height for bounds checking
            map_width: Map width for bounds checking
            map_manager: Optional map manager for wall checking
        """
        if not self.initialized:
            return

        dr, dc = action_delta

        for particle in self.particles:
            # Sample noise from Gaussian distribution
            # Noise represents uncertainty in dead reckoning
            noise_r = int(self._rng.gauss(0, self.motion_noise_std))
            noise_c = int(self._rng.gauss(0, self.motion_noise_std))

            # Apply motion with noise
            new_r = particle.row + dr + noise_r
            new_c = particle.col + dc + noise_c

            # Clamp to map bounds
            new_r = max(0, min(new_r, map_height - 1))
            new_c = max(0, min(new_c, map_width - 1))

            # Check if particle hit a known wall
            # is_traversable returns False for walls
            if map_manager and not map_manager.is_traversable(new_r, new_c):
                # Particle hit wall - very unlikely this is correct position
                # Keep particle at old position but heavily penalize
                particle.weight *= 0.01
            else:
                # Update particle position
                particle.row = new_r
                particle.col = new_c
                # Small penalty for any move (motion uncertainty)
                particle.weight *= 0.98

        # Normalize weights after prediction
        self._normalize_weights()

    def update(self, landmark_observations: list[LandmarkObservation]) -> None:
        """Update step: reweight particles based on sensor observations.

        For each particle, compute likelihood of observing the given landmarks
        from that position. Particles consistent with observations get higher weights.

        Args:
            landmark_observations: List of landmark observations with positions and distances
        """
        if not self.initialized or not landmark_observations:
            return

        for particle in self.particles:
            likelihood = 1.0

            # Compute likelihood for each landmark observation
            for obs in landmark_observations:
                # Expected distance if particle is at correct position
                expected_dist = abs(particle.row - obs.landmark_pos.row) + abs(particle.col - obs.landmark_pos.col)

                # Error between expected and observed distance
                error = abs(expected_dist - obs.observed_distance)

                # Gaussian likelihood: exp(-error^2 / (2 * sigma^2))
                # Small error → high likelihood, large error → low likelihood
                obs_likelihood = math.exp(-(error**2) / (2 * self.sensor_noise_std**2))

                likelihood *= obs_likelihood

            # Update particle weight by likelihood
            particle.weight *= likelihood

        # Normalize weights
        self._normalize_weights()
        self._update_statistics()

        self._logger.debug(
            f"  PARTICLE FILTER: Updated with {len(landmark_observations)} landmarks, "
            f"uncertainty={self.uncertainty:.1f}"
        )

    def resample(self) -> None:
        """Resample particles using low-variance resampling.

        Creates new particle set by sampling from current particles with
        replacement, weighted by their likelihood. This concentrates particles
        around likely positions and discards unlikely hypotheses.

        Uses systematic/low-variance resampling for efficiency.
        """
        if not self.initialized:
            return

        # Check if resampling is needed (effective particles low)
        if self.effective_particles > self.num_particles * 0.5:
            return  # Still diverse enough

        new_particles: list[Particle] = []

        # Build cumulative distribution
        weights = [p.weight for p in self.particles]
        cumsum = np.cumsum(weights)

        # Low-variance systematic resampling
        # Sample positions uniformly with single random offset
        step = cumsum[-1] / self.num_particles
        random_offset = self._rng.uniform(0, step)
        positions = [random_offset + i * step for i in range(self.num_particles)]

        # Sample particles
        particle_idx = 0
        for pos in positions:
            # Find first particle with cumsum >= pos
            while particle_idx < len(self.particles) and cumsum[particle_idx] < pos:
                particle_idx += 1

            if particle_idx < len(self.particles):
                # Copy this particle (sample with replacement)
                old_particle = self.particles[particle_idx]
                new_particles.append(Particle(old_particle.row, old_particle.col, 1.0 / self.num_particles))

        self.particles = new_particles
        self._update_statistics()

        self._logger.debug(f"  PARTICLE FILTER: Resampled, effective_particles={self.effective_particles:.1f}")

    def get_position_estimate(self) -> Position:
        """Get current position estimate as weighted mean of particles.

        Returns:
            Position estimate
        """
        if not self.initialized or not self.particles:
            return Position(0, 0)

        # Weighted average
        total_weight = sum(p.weight for p in self.particles)
        if total_weight == 0:
            # All weights collapsed - return center of mass
            avg_r = sum(p.row for p in self.particles) / len(self.particles)
            avg_c = sum(p.col for p in self.particles) / len(self.particles)
        else:
            avg_r = sum(p.row * p.weight for p in self.particles) / total_weight
            avg_c = sum(p.col * p.weight for p in self.particles) / total_weight

        return Position(int(round(avg_r)), int(round(avg_c)))

    def get_uncertainty(self) -> float:
        """Get current position uncertainty (standard deviation).

        Measures spread of particle cloud. Low values indicate high confidence,
        high values indicate uncertainty or multi-modal distribution.

        Returns:
            Standard deviation of particle positions in cells
        """
        return self.uncertainty

    def get_effective_particles(self) -> float:
        """Get effective number of particles (measure of diversity).

        Effective particles = 1 / sum(w_i^2)

        High value (close to num_particles) = diverse hypotheses
        Low value (close to 1) = collapsed to single hypothesis

        Returns:
            Effective number of particles
        """
        return self.effective_particles

    def _normalize_weights(self) -> None:
        """Normalize particle weights to sum to 1."""
        total = sum(p.weight for p in self.particles)
        if total > 0:
            for p in self.particles:
                p.weight /= total
        else:
            # All weights zero - reset to uniform
            uniform_weight = 1.0 / len(self.particles)
            for p in self.particles:
                p.weight = uniform_weight

    def _update_statistics(self) -> None:
        """Update filter statistics (uncertainty, effective particles)."""
        if not self.particles:
            return

        # Compute uncertainty (standard deviation of particle cloud)
        est_pos = self.get_position_estimate()
        variance = sum(((p.row - est_pos.row) ** 2 + (p.col - est_pos.col) ** 2) * p.weight for p in self.particles)
        self.uncertainty = math.sqrt(variance)

        # Compute effective particles: 1 / sum(w_i^2)
        # Measures how collapsed the distribution is
        sum_weights_squared = sum(p.weight**2 for p in self.particles)
        self.effective_particles = 1.0 / sum_weights_squared if sum_weights_squared > 0 else 0.0
