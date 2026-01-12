🎯 Policy Evaluation Results (3 episodes per mission)

┌───────────────────┬────────────┬──────────────┬───────────┐
│ Mission           │ Avg Hearts │ Success Rate │ Episodes  │
├───────────────────┼────────────┼──────────────┼───────────┤
│ Training Facility │        1.7 │         100% │ [2, 2, 1] │
│ TF Easy           │        3.3 │         100% │ [6, 2, 2] │
│ Hello World       │        0.0 │           0% │ [0, 0, 0] │
│ Machina 1         │        0.7 │          33% │ [2, 0, 0] │
└───────────────────┴────────────┴──────────────┴───────────┘

Overall Performance:
• Average hearts: 1.4
• Average success rate: 58%

Analysis by Mission:

✅ Training Facility (1.7 hearts, 100% success)
- Excellent performance
- Consistent 1-2 hearts per episode
- All 3 seeds succeeded

✅ TF Easy Hearts (3.3 hearts, 100% success)
- Outstanding performance
- 2-6 hearts per episode (impressive variance)
- All 3 seeds succeeded

❌ Hello World (0.0 hearts, 0% failure)
- Complete failure
- 0 hearts across all episodes
- Different map layout likely causes navigation/discovery issues

⚠️ Machina 1 (0.7 hearts, 33% success)
- Poor performance
- Only 1 out of 3 seeds succeeded (2 hearts)
- Map-specific challenges

Key Findings:

1. Strong on Training Facility missions - optimized for these maps
2. Struggles on open-world missions - Hello World and Machina have different layouts/constraints
3. Variability in performance - seeds 100 performs best, others struggle
4. Episodes still run long - 9000+ steps even when failing, needs early termination

Recommendations:

1. Add early termination when goals met (state.hearts >= target_hearts)
2. Investigate Hello World failures - why 0 hearts? Different resource distribution?
3. Map-specific tuning - exploration radius, recharge thresholds may need per-mission configuration
4. Better stuck recovery - still seeing 9000+ step episodes with oscillation

The optimizations successfully fixed the training facility performance (100% success!), but other missions need additional work.
