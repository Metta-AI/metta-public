"""Test to verify movement coordinate system matches observation coordinate system.

This will help diagnose if move_north/south/east/west directions match
the observation grid's row/col system.
"""


# Print how we interpret the observation grid
print("Our coordinate interpretation:")
print("- Observation is (row, col) format")
print("- Row 0 is TOP, increasing downward (north = -row, south = +row)")
print("- Col 0 is LEFT, increasing rightward (west = -col, east = +col)")
print()
print("Movement deltas:")
print("  north: (-1, 0)  # decrease row")
print("  south: (+1, 0)  # increase row")
print("  east:  (0, +1)  # increase col")
print("  west:  (0, -1)  # decrease col")
print()
print("If agent is at observation center (5, 5):")
print("  north -> (4, 5)  # row decreases")
print("  south -> (6, 5)  # row increases")
print("  east -> (5, 6)   # col increases")
print("  west -> (5, 4)   # col decreases")
