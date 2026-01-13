"""Probabilistic position representation for harvest agents.

Represents agent position as a 2D Gaussian distribution rather than a point estimate.
This enables principled uncertainty tracking and confidence-based decision making.

Mathematical model:
    position ~ N(mean, covariance)
    where mean = (row, col) and covariance = [[var_r, cov_rc], [cov_rc, var_c]]

For computational simplicity, we use a diagonal covariance (independent row/col variance).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class PositionBelief:
    """Gaussian representation of agent position.

    Attributes:
        mean_row: Expected row position
        mean_col: Expected column position
        variance_row: Uncertainty in row direction (cells^2)
        variance_col: Uncertainty in column direction (cells^2)
        confidence: Overall position confidence (0.0 to 1.0)
        last_triangulation_step: Step when last triangulation succeeded
        triangulation_count: Total successful triangulations
    """

    mean_row: float = 250.0  # Default to map center
    mean_col: float = 250.0
    variance_row: float = 25.0  # Start with high uncertainty (5 cells std)
    variance_col: float = 25.0
    confidence: float = 0.0  # Start with no confidence
    last_triangulation_step: int = 0
    triangulation_count: int = 0

    # History for drift detection
    _position_history: list[tuple[float, float]] = field(default_factory=list)
    _max_history: int = 20

    @property
    def position(self) -> tuple[int, int]:
        """Get position as integer (row, col) tuple."""
        return (int(round(self.mean_row)), int(round(self.mean_col)))

    @property
    def row(self) -> int:
        """Get row as integer."""
        return int(round(self.mean_row))

    @property
    def col(self) -> int:
        """Get column as integer."""
        return int(round(self.mean_col))

    @property
    def std_row(self) -> float:
        """Standard deviation in row direction."""
        return math.sqrt(self.variance_row)

    @property
    def std_col(self) -> float:
        """Standard deviation in column direction."""
        return math.sqrt(self.variance_col)

    @property
    def uncertainty(self) -> float:
        """Total uncertainty as RMS of row and col standard deviations."""
        return math.sqrt(self.variance_row + self.variance_col)

    def should_trust(self, confidence_threshold: float = 0.7) -> bool:
        """Check if position belief is trustworthy.

        Args:
            confidence_threshold: Minimum confidence to trust (0.0 to 1.0)

        Returns:
            True if confidence exceeds threshold
        """
        return self.confidence >= confidence_threshold

    def should_update_map(self) -> bool:
        """Check if position is reliable enough to update map.

        More stringent than should_trust() - requires high confidence
        AND low uncertainty to prevent map corruption.

        Returns:
            True if safe to update map based on this position
        """
        # Require high confidence
        if self.confidence < 0.8:
            return False

        # Require low uncertainty (< 3 cells std dev)
        if self.uncertainty > 3.0:
            return False

        # Require at least 3 successful triangulations
        if self.triangulation_count < 3:
            return False

        return True

    def predict(self, dr: int, dc: int, motion_noise: float = 0.3) -> None:
        """Prediction step: update position belief for intended motion.

        Models the uncertainty that accumulates during dead reckoning.
        Position mean moves by (dr, dc), variance increases.

        Args:
            dr: Intended row delta
            dc: Intended column delta
            motion_noise: Motion noise standard deviation (cells)
        """
        # Update mean
        self.mean_row += dr
        self.mean_col += dc

        # Add motion uncertainty (variance grows)
        motion_variance = motion_noise ** 2
        self.variance_row += motion_variance
        self.variance_col += motion_variance

        # Confidence decays slightly with each motion
        self.confidence *= 0.98

        # Cap variance to prevent explosion
        max_variance = 100.0  # 10 cells std dev max
        self.variance_row = min(self.variance_row, max_variance)
        self.variance_col = min(self.variance_col, max_variance)

    def update_from_triangulation(
        self,
        observed_row: int,
        observed_col: int,
        observation_variance: float = 1.0,
        step_count: int = 0,
    ) -> bool:
        """Update position belief from triangulation observation.

        Uses Kalman filter update equations to combine prior belief
        with new observation. Returns whether update was accepted.

        Args:
            observed_row: Triangulated row position
            observed_col: Triangulated column position
            observation_variance: Variance of triangulation (cells^2)
            step_count: Current step number

        Returns:
            True if update was accepted, False if rejected as outlier
        """
        # Compute innovation (difference between observation and prediction)
        innovation_row = observed_row - self.mean_row
        innovation_col = observed_col - self.mean_col
        innovation_distance = math.sqrt(innovation_row ** 2 + innovation_col ** 2)

        # Outlier rejection: reject observations too far from current belief
        # Use 3-sigma rule: reject if innovation > 3 * sqrt(prior_var + obs_var)
        combined_std = math.sqrt(self.variance_row + self.variance_col + 2 * observation_variance)
        outlier_threshold = 3.0 * combined_std

        # Also have an absolute threshold for early game when variance is high
        absolute_threshold = 50.0  # Never accept jumps > 50 cells

        if innovation_distance > min(outlier_threshold, absolute_threshold):
            # Potential outlier - don't update, but decay confidence
            self.confidence *= 0.95
            return False

        # Kalman gain: K = prior_var / (prior_var + obs_var)
        # Higher K means trust observation more, lower K means trust prior more
        kalman_gain_row = self.variance_row / (self.variance_row + observation_variance)
        kalman_gain_col = self.variance_col / (self.variance_col + observation_variance)

        # Update mean: new_mean = prior_mean + K * innovation
        self.mean_row += kalman_gain_row * innovation_row
        self.mean_col += kalman_gain_col * innovation_col

        # Update variance: new_var = (1 - K) * prior_var
        self.variance_row = (1 - kalman_gain_row) * self.variance_row
        self.variance_col = (1 - kalman_gain_col) * self.variance_col

        # Prevent variance from collapsing to zero
        min_variance = 0.1
        self.variance_row = max(self.variance_row, min_variance)
        self.variance_col = max(self.variance_col, min_variance)

        # Update confidence based on how consistent this observation is
        # Small innovation = high confidence boost, large innovation = small boost
        consistency = math.exp(-innovation_distance / 10.0)
        confidence_boost = 0.1 * consistency

        # Confidence increases toward 1.0
        self.confidence = min(1.0, self.confidence + confidence_boost)

        # Track triangulation success
        self.last_triangulation_step = step_count
        self.triangulation_count += 1

        # Record position history for drift detection
        self._position_history.append((self.mean_row, self.mean_col))
        if len(self._position_history) > self._max_history:
            self._position_history.pop(0)

        return True

    def update_from_particle_filter(
        self,
        pf_row: int,
        pf_col: int,
        pf_uncertainty: float,
    ) -> None:
        """Update position belief from particle filter estimate.

        Used when triangulation is unavailable. Less trusted than
        triangulation but better than pure dead reckoning.

        Args:
            pf_row: Particle filter row estimate
            pf_col: Particle filter column estimate
            pf_uncertainty: Particle filter uncertainty (std dev in cells)
        """
        # Particle filter is less reliable, use higher observation variance
        pf_variance = max(pf_uncertainty ** 2, 4.0)  # At least 2 cells std

        # Compute Kalman update (same as triangulation but with less trust)
        kalman_gain_row = self.variance_row / (self.variance_row + pf_variance)
        kalman_gain_col = self.variance_col / (self.variance_col + pf_variance)

        innovation_row = pf_row - self.mean_row
        innovation_col = pf_col - self.mean_col

        # Only update if innovation is reasonable (< 20 cells)
        if abs(innovation_row) < 20 and abs(innovation_col) < 20:
            self.mean_row += kalman_gain_row * innovation_row
            self.mean_col += kalman_gain_col * innovation_col

            self.variance_row = (1 - kalman_gain_row) * self.variance_row
            self.variance_col = (1 - kalman_gain_col) * self.variance_col

            # Smaller confidence boost than triangulation
            self.confidence = min(1.0, self.confidence + 0.02)

    def reset(
        self,
        row: int,
        col: int,
        variance: float = 25.0,
        confidence: float = 0.5,
    ) -> None:
        """Reset belief to a specific position with given uncertainty.

        Used when external information (e.g., spawn point) gives us
        a known position.

        Args:
            row: Reset row position
            col: Reset column position
            variance: Initial variance (default: 5 cells std)
            confidence: Initial confidence
        """
        self.mean_row = float(row)
        self.mean_col = float(col)
        self.variance_row = variance
        self.variance_col = variance
        self.confidence = confidence
        self._position_history.clear()

    def clamp_to_bounds(self, map_height: int, map_width: int) -> None:
        """Clamp position mean to map bounds.

        Args:
            map_height: Maximum row (exclusive)
            map_width: Maximum column (exclusive)
        """
        self.mean_row = max(0.0, min(float(map_height - 1), self.mean_row))
        self.mean_col = max(0.0, min(float(map_width - 1), self.mean_col))

    def detect_drift(self, threshold: float = 15.0) -> bool:
        """Detect if position has drifted significantly.

        Checks if recent position updates show erratic behavior
        (large jumps) that suggests position tracking has failed.

        Args:
            threshold: Maximum reasonable movement in recent history

        Returns:
            True if drift detected
        """
        if len(self._position_history) < 5:
            return False

        # Check for large jumps in recent history
        for i in range(1, min(5, len(self._position_history))):
            prev = self._position_history[-i - 1]
            curr = self._position_history[-i]
            distance = math.sqrt((curr[0] - prev[0]) ** 2 + (curr[1] - prev[1]) ** 2)
            if distance > threshold:
                return True

        return False

    def __repr__(self) -> str:
        return (
            f"PositionBelief(pos=({self.row}, {self.col}), "
            f"std=({self.std_row:.1f}, {self.std_col:.1f}), "
            f"conf={self.confidence:.2f})"
        )
