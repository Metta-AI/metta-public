# Richard Higgins - Codex usage analysis

This document summarizes local Codex CLI usage across workspaces and provides a deep analysis of session patterns,
intent distribution, prompt structure, and assistant response characteristics. It is intended to capture how I (Richard
Higgins) actually use Codex in day-to-day work.

## Scope and data sources

![scope](richard_scope.png)

- Data source: local Codex CLI session logs under `~/.codex/sessions/2025` and `~/.codex/sessions/2026`.
- Target workspaces (combined set, inferred from `cwd`):
  - `/Users/relh/Code/PufferLib`
  - `/Users/relh/Code/dummyspace/metta`
  - `/Users/relh/Code/dummyspace/metta/PufferLib`
  - `/Users/relh/Code/dummyspace/tribal-village`
  - `/Users/relh/Code/fifthspace/tribal-village`
  - `/Users/relh/Code/fourthspace/metta`
  - `/Users/relh/Code/fourthspace/tribal-village`
  - `/Users/relh/Code/metta`
  - `/Users/relh/Code/metta/packages`
  - `/Users/relh/Code/metta/packages/cogames/src/cogames/policy/nim_agents`
  - `/Users/relh/Code/thirdspace`
  - `/Users/relh/Code/thirdspace/metta`
  - `/Users/relh/Code/thirdspace/tribal-village`
  - `/Users/relh/Code/tribal-village`
  - `/Users/relh/Code/workspace`
  - `/Users/relh/Code/workspace/metta`
  - `/Users/relh/Code/workspace/tribal-village`
- Sessions scanned: 1095 session files (all found under those years).
- Sessions matched to these workspaces: 1060
- Time span: 2025-11-05 to 2026-01-20 (UTC timestamps from logs).
- Filtering: removed system-injected items (AGENTS instructions, environment context blocks, and internal <user_action>
  payloads).
- Repeated prompts are retained; no de-duplication is applied.
- Character set: non-ASCII characters were stripped to keep this file ASCII-only.

## Executive summary

![exec summary](richard_exec_summary.png)

- Total prompts: 8389 across 1060 sessions.
- Questions vs. imperatives: 5208 questions (62.1%) vs 3181 imperatives (37.9%).
- Top intent categories by volume: How-to/questions (1585, 18.9%), Other (1408, 16.8%), Implementation/refactor (1400,
  16.7%).
- Multi-step directives (has 'and/then' + action verb): 3180 (37.9%).
- Prompts with file paths: 2304 (27.5%); with explicit commands: 2192 (26.1%).
- Assistant responses analyzed: 7797 (median 117 words; p90 280).

## Dataset overview

![dataset overview](richard_dataset_overview.png)

- Total user prompts (after filtering): 8389
- Prompt length: median 23 words (p25 13, p75 47, p90 119)
- Session length: median 3 prompts (mean 9.4, p75 9, p90 25, max 166)
- Short follow-ups (<= 6 words): 565 (6.7%)
- Very short follow-ups (<= 3 words): 136 (1.6%)
- Long prompts (> 200 words): 385 (4.6%)

## Session structure

![session structure](richard_session_structure.png)

Distribution of prompts per session:

| Prompts per session | Sessions |
| ------------------- | -------: |
| <= 1                |      354 |
| <= 2                |      432 |
| <= 3                |      485 |
| <= 5                |      570 |
| <= 8                |      647 |
| <= 13               |      714 |
| <= 21               |      775 |
| <= 34               |      825 |
| > 34                |       63 |

- Interpretation: the modal session is a single prompt, but there is a long tail of multi-step sessions (p90 = 25
  prompts).
- Review mode used in 120 sessions; context compaction in 65 sessions; aborted turns in 257 sessions.

## Intent taxonomy (fine-grained)

![intent taxonomy](richard_intent_taxonomy.png)

The categories below are assigned by keyword heuristics. A prompt is assigned to the first matching category in this
order:

- PR review/audit
- PR management/metadata
- Git/branch operations
- Implementation/refactor
- Build/run/install
- Tests/CI
- Lint/format
- Debugging/triage
- Docs/copy
- Analysis/research
- How-to/questions
- Ops/workflow
- Other

## Category distribution (combined)

![category distribution](richard_category_distribution.png)

| Category                | Count | Share |
| ----------------------- | ----: | ----: |
| PR review/audit         |   685 |  8.2% |
| PR management/metadata  |   552 |  6.6% |
| Git/branch operations   |  1321 | 15.7% |
| Implementation/refactor |  1400 | 16.7% |
| Build/run/install       |  1051 | 12.5% |
| Tests/CI                |    74 |  0.9% |
| Lint/format             |    22 |  0.3% |
| Debugging/triage        |   102 |  1.2% |
| Docs/copy               |    60 |  0.7% |
| Analysis/research       |   126 |  1.5% |
| How-to/questions        |  1585 | 18.9% |
| Ops/workflow            |     3 |  0.0% |
| Other                   |  1408 | 16.8% |

## Semantic groupings

![semantic groupings](richard_semantic_groupings.png)

These groupings roll up the fine-grained categories into broader intent clusters:

| Group                        | Included categories                                            | Count | Share |
| ---------------------------- | -------------------------------------------------------------- | ----: | ----: |
| Coordination and code review | PR review/audit, PR management/metadata, Git/branch operations |  2558 | 30.5% |
| Change-making                | Implementation/refactor, Docs/copy                             |  1460 | 17.4% |
| Execution and validation     | Build/run/install, Tests/CI, Lint/format                       |  1147 | 13.7% |
| Debugging and investigation  | Debugging/triage, Analysis/research                            |   228 |  2.7% |
| How-to and workflow          | How-to/questions, Ops/workflow                                 |  1588 | 18.9% |
| Other/uncategorized          | Other                                                          |  1408 | 16.8% |

## Dominant session archetypes

![dominant archetypes](richard_dominant_archetypes.png)

Dominant category per session (based on most frequent prompt category within the session):

| Dominant category       | Sessions | Share |
| ----------------------- | -------: | ----: |
| PR review/audit         |      240 | 22.6% |
| Git/branch operations   |      136 | 12.8% |
| Implementation/refactor |      118 | 11.1% |
| Other                   |      113 | 10.7% |
| How-to/questions        |      110 | 10.4% |
| Build/run/install       |       86 |  8.1% |
| PR management/metadata  |       69 |  6.5% |
| Tests/CI                |        6 |  0.6% |
| Debugging/triage        |        3 |  0.3% |
| Analysis/research       |        2 |  0.2% |
| Docs/copy               |        2 |  0.2% |
| Lint/format             |        2 |  0.2% |
| Ops/workflow            |        1 |  0.1% |

## Workflow flows (category sequences)

![workflow flows](richard_workflow_flows.png)

Common category sequences within multi-prompt sessions (consecutive duplicates collapsed). These labels refer to the
intent categories above: `impl_change` (implementation/refactor), `howto_question` (how-to/questions), `build_run`
(build/run/install), `git_branch` (git/branch operations), and `other` (uncategorized). A 2-step flow means two
successive intent categories in a session; a 3-step flow means three in order. The group-level flows are the same
sequences but using the broader intent clusters. For a visual view of these transitions, see
`docs/ai/richard_flow_dendrogram.png`.

Top 2-step flows:

- How-to/questions -> Other (295), Other -> How-to/questions (270), Implementation/refactor -> How-to/questions (266),
  How-to/questions -> Implementation/refactor (249), Implementation/refactor -> Other (225), Git/branch operations ->
  How-to/questions (192), Git/branch operations -> Implementation/refactor (189), Build/run/install -> How-to/questions
  (184), Other -> Implementation/refactor (179), How-to/questions -> Git/branch operations (171),
  Implementation/refactor -> Git/branch operations (169), How-to/questions -> Build/run/install (166)

Top 3-step flows:

- How-to/questions -> Other -> How-to/questions (103), Other -> How-to/questions -> Other (85), Implementation/refactor
  -> How-to/questions -> Implementation/refactor (76), Implementation/refactor -> How-to/questions -> Other (66),
  How-to/questions -> Implementation/refactor -> How-to/questions (62), How-to/questions -> Implementation/refactor ->
  Other (60), Implementation/refactor -> Other -> How-to/questions (58), Other -> Implementation/refactor -> Other (57),
  Implementation/refactor -> Other -> Implementation/refactor (51), Other -> Implementation/refactor -> How-to/questions
  (46), How-to/questions -> Build/run/install -> Other (46), Other -> How-to/questions -> Implementation/refactor (46)

Group-level flows (intent clusters):

- Coordination and code review -> Change-making -> Coordination and code review (147), Change-making -> Coordination and
  code review -> Change-making (122), Coordination and code review -> Other/uncategorized -> Coordination and code
  review (111), Coordination and code review -> How-to and workflow -> Coordination and code review (109), How-to and
  workflow -> Other/uncategorized -> How-to and workflow (103), Coordination and code review -> Change-making -> How-to
  and workflow (96), Coordination and code review -> Execution and validation -> Coordination and code review (89),
  Other/uncategorized -> How-to and workflow -> Other/uncategorized (85), How-to and workflow -> Coordination and code
  review -> How-to and workflow (83), Change-making -> How-to and workflow -> Change-making (79)

## Codebase focus (paths referenced in prompts)

![codebase focus](richard_codebase_focus.png)

This is a proxy for where editing attention concentrates. It is based on file-path mentions inside prompts (repeats
counted), not on actual diffs.

- Prompts with at least one path: 2304 (27.5%)
- Total path mentions: 8607

Top-level directories referenced:

| Directory   | Mentions | Share |
| ----------- | -------: | ----: |
| packages    |      813 | 31.8% |
| metta       |      376 | 14.7% |
| tests       |      296 | 11.6% |
| tools       |      188 |  7.3% |
| src         |      149 |  5.8% |
| train_dir   |      148 |  5.8% |
| data        |       89 |  3.5% |
| devops      |       85 |  3.3% |
| agent       |       80 |  3.1% |
| recipes     |       78 |  3.0% |
| docs        |       52 |  2.0% |
| common      |       41 |  1.6% |
| cogames     |       38 |  1.5% |
| mettagrid   |       36 |  1.4% |
| experiments |       28 |  1.1% |

Within `metta/` (subfolders, counts >= 3):

| Subfolder | Mentions | Share |
| --------- | -------: | ----: |
| rl        |      238 | 63.3% |
| cogworks  |       40 | 10.6% |
| tools     |       33 |  8.8% |
| sim       |       28 |  7.4% |
| packages  |        9 |  2.4% |
| devops    |        6 |  1.6% |
| setup     |        5 |  1.3% |
| utils     |        3 |  0.8% |
| metta     |        3 |  0.8% |

Within `packages/` (package names, counts >= 2):

| Package        | Mentions | Share |
| -------------- | -------: | ----: |
| cogames        |      361 | 44.4% |
| mettagrid      |      339 | 41.7% |
| tribal_village |       44 |  5.4% |
| cortex         |       27 |  3.3% |
| pufferlib-core |       19 |  2.3% |
| alo            |       16 |  2.0% |
| gitta          |        2 |  0.2% |

## Flow diagrams (ASCII)

![flow diagrams](richard_flow_diagrams.png)

Text-only views of the most common flow patterns:

Top 2-step transitions (tree view):

```
How-to/questions
├─ Other (295)
├─ Implementation/refactor (249)
├─ Git/branch operations (171)
└─ Build/run/install (166)
Other
├─ How-to/questions (270)
├─ Implementation/refactor (179)
├─ Git/branch operations (163)
└─ Build/run/install (135)
Implementation/refactor
├─ How-to/questions (266)
├─ Other (225)
└─ Git/branch operations (169)
Git/branch operations
├─ How-to/questions (192)
├─ Implementation/refactor (189)
├─ Other (155)
└─ Build/run/install (147)
Build/run/install
├─ How-to/questions (184)
├─ Other (147)
├─ Git/branch operations (138)
└─ Implementation/refactor (117)
```

Top 3-step transitions (path list):

```
How-to/questions -> Other -> How-to/questions (103)
Other -> How-to/questions -> Other (85)
Implementation/refactor -> How-to/questions -> Implementation/refactor (76)
Implementation/refactor -> How-to/questions -> Other (66)
How-to/questions -> Implementation/refactor -> How-to/questions (62)
How-to/questions -> Implementation/refactor -> Other (60)
Implementation/refactor -> Other -> How-to/questions (58)
Other -> Implementation/refactor -> Other (57)
Implementation/refactor -> Other -> Implementation/refactor (51)
Other -> Implementation/refactor -> How-to/questions (46)
How-to/questions -> Build/run/install -> Other (46)
Other -> How-to/questions -> Implementation/refactor (46)
```

Group-level transitions (path list):

```
Coordination and code review -> Change-making -> Coordination and code review (147)
Change-making -> Coordination and code review -> Change-making (122)
Coordination and code review -> Other/uncategorized -> Coordination and code review (111)
Coordination and code review -> How-to and workflow -> Coordination and code review (109)
How-to and workflow -> Other/uncategorized -> How-to and workflow (103)
Coordination and code review -> Change-making -> How-to and workflow (96)
Coordination and code review -> Execution and validation -> Coordination and code review (89)
Other/uncategorized -> How-to and workflow -> Other/uncategorized (85)
How-to and workflow -> Coordination and code review -> How-to and workflow (83)
Change-making -> How-to and workflow -> Change-making (79)
```

## Prompt composition and specificity

![prompt composition](richard_prompt_composition.png)

Heuristic indicators of prompt structure and specificity:

- Multi-step directives (has 'and/then' + action verb): 3180 (37.9%)
- Starts with 'can you': 1440 (17.2%)
- Starts with 'please': 300 (3.6%)
- Mentions review/audit: 685 (8.2%)
- Mentions diff/compare/vs: 522 (6.2%)
- Mentions run/execute: 1398 (16.7%)
- Mentions tests/CI: 380 (4.5%)
- Mentions lint/format: 227 (2.7%)
- Mentions fix: 696 (8.3%)
- Mentions refactor/simplify/cleanup: 663 (7.9%)
- Includes file path or filename: 2304 (27.5%)
- Includes explicit command/tool reference: 2192 (26.1%)
- Includes URL: 180 (2.1%)
- Includes PR reference (#NNNN): 41 (0.5%)
- Includes backticked code/commands: 315 (3.8%)
- Contains error/trace indicators: 858 (10.2%)

## Assistant response analysis

![response analysis](richard_response_analysis.png)

- Total assistant responses: 7797
- Response length: median 117 words (p25 69, p75 185, p90 280)

Response length buckets:

| Response length (words) | Count | Share |
| ----------------------- | ----: | ----: |
| <= 10                   |    31 |  0.4% |
| <= 25                   |   190 |  2.4% |
| <= 50                   |   952 | 12.2% |
| <= 100                  |  2100 | 26.9% |
| <= 200                  |  2874 | 36.9% |
| <= 400                  |  1371 | 17.6% |
| > 400                   |   279 |  3.6% |

Assistant response content signals:

- Contains code fences: 829 (10.6%)
- Contains diff/patch markers: 5 (0.1%)
- Contains bullet lists: 5707 (73.2%)
- Mentions tests not run: 292 (3.7%)
- Mentions tests run/passed: 300 (3.8%)

Change size proxy (based on number of file paths mentioned in a response):

- Small (0-1 files): 2335 (29.9%)
- Medium (2-4 files): 2857 (36.6%)
- Large (5+ files): 2605 (33.4%)

Large change responses by dominant session category (top categories):

| Dominant category       | Large responses | Share of large |
| ----------------------- | --------------: | -------------: |
| Other                   |             696 |          26.7% |
| How-to/questions        |             508 |          19.5% |
| Git/branch operations   |             413 |          15.9% |
| Implementation/refactor |             370 |          14.2% |
| Build/run/install       |             315 |          12.1% |

## Assistant failure modes and oversight signals

![failure modes](richard_failure_modes.png)

These counts capture explicit signals in assistant responses (self-reported uncertainty, inability, or incomplete
execution).

- Blocked/permission/sandbox mentions: 330 (4.2%)
- Tool/command failure mentions: 12 (0.2%)
- Uncertainty language: 233 (3.0%)
- Explicit mistake signals: 0 (0.0%)
- Apologies: 9 (0.1%)
- Tests not run: 292 (3.7%)
- Clarification requests: 32 (0.4%)

Interpretation: these are lower-bound indicators of oversight or friction because they rely on explicit self-reporting
in text. Actual misses are likely higher than these counts suggest.

## Category transitions within sessions

![category transitions](richard_category_transitions.png)

Most common transitions between prompt categories in multi-prompt sessions:

- How-to/questions -> Other (295), Other -> How-to/questions (270), Implementation/refactor -> How-to/questions (266),
  How-to/questions -> Implementation/refactor (249), Implementation/refactor -> Other (225), Git/branch operations ->
  How-to/questions (192), Git/branch operations -> Implementation/refactor (189), Build/run/install -> How-to/questions
  (184), Other -> Implementation/refactor (179), How-to/questions -> Git/branch operations (171),
  Implementation/refactor -> Git/branch operations (169), How-to/questions -> Build/run/install (166)

## Temporal trends

![temporal trends](richard_temporal_trends.png)

Prompt and session volume by month:

| Month   | Prompts | Sessions |
| ------- | ------: | -------: |
| 2025-11 |    2059 |      263 |
| 2025-12 |    3708 |      538 |
| 2026-01 |    2622 |      259 |

- Note: 2026 data currently covers January only, so year-over-year comparisons are not like-for-like.

## Lexical themes (filtered prompts only)

![lexical themes](richard_lexical_themes.png)

Lexical analysis was run on prompts <= 200 words to reduce skew from log dumps and large pasted outputs.

Top unigrams:

- the (10219), to (6857), and (5834), we (5551), can (4746), you (4180), a (3671), this (3400), that (3220), of (3052),
  i (3004), it (2895), is (2684), in (2568), our (2543), for (2354), policy (1933), run (1913), s (1808), metta (1611)

Top bigrams:

- can you (2922), can we (889), i think (818), want to (815), tribal village (683), of the (674), our branch (557), in
  the (546), we want (527), and then (524), make sure (480), we can (466), to make (417), users relh (402), to the
  (384), to be (376), the code (350), we re (340), we have (335), that we (330)

## Tool and command mentions

![tool mentions](richard_tool_mentions.png)

Commands/tools referenced in prompts (keyword match):

- git: 554, python: 410, uv: 372, gt: 98, gh: 81, wandb: 70, docker: 30, bazel: 15, pip: 13, tmux: 8, npm: 2

## Common prompt openers

![prompt openers](richard_prompt_openers.png)

Top first words across prompts (alphabetic only):

- can (1846), i (710), great (699), please (301), we (253), review (202), packages (182), hi (168), is (145), this
  (137), metta (137), what (128), no (119), yes (118), do (115), lets (114), warning (110), let (90), the (86), are (82)

## Observed prompt archetypes

![archetypes](richard_archetypes.png)

These describe common prompt shapes and the workflow intent behind them:

- Review/audit prompts: ask for prioritized findings against `main` or a merge base, typically with `git diff` or PR
  references.
- PR metadata maintenance: requests to update titles/descriptions, check CI status, or manage Graphite stacks. These are
  short, directive prompts.
- Implementation/refactor asks: direct changes with conciseness constraints, often to reduce indirection or inline
  helpers, sometimes accompanied by follow-up checks.
- Execution and validation: run a command, test a checkpoint, or reproduce a failure. These often chain actions (run +
  verify + summarize).
- Debugging/triage: include error messages, logs, or CI failures and ask for investigation or fixes.
- How-to queries: short questions about usage, behavior, or differences between versions, frequently used for quick
  clarification.
- Meta-planning prompts: process or workflow guidance, such as "how should we structure this" or "what should we do
  next".
- Branch hygiene prompts: audit against `origin/main`, clean up diffs, or check for unintended changes before merge.
- Compatibility/safety prompts: validate backwards compatibility, optional dependency behavior, or safe defaults before
  release.
- Tooling configuration prompts: set up linters, formatters, or CLI flags to keep workflows consistent and repeatable.

## Investigation patterns (more in-depth)

![investigation patterns](richard_investigation_patterns.png)

Common investigation flows that show up across sessions:

- Repro-first: run the command or reproduce the failure, then collect the minimal failing output.
- Diff-first: compare branch vs `main` or a merge base, then focus on changes that touch the failing surface area.
- Read-the-errors: parse the traceback/logs and trace to the first actionable frame.
- Narrow the scope: ask for the smallest file set or command to reduce uncertainty before making changes.
- Verify the fix: re-run the command, lint, or targeted test to confirm the change.
- Summarize impact: provide a short explanation of the root cause, fix, and any follow-up work.

## Prompt templates that match my usage

![prompt templates](richard_prompt_templates.png)

- "Can you [task] in [file/path], then [run command], and summarize changes?"
- "Please update [file] to [behavior], keep it concise, and run [lint/test]."
- "Review the diff vs main and list prioritized findings."
- "How do I [action] in this repo? Provide exact commands."
- "Refactor [module] to [goal], avoid unrelated changes."
- "Fix [error/traceback] and explain the root cause."
- "Audit our branch for unintended changes vs main and suggest cleanups."
- "Run [command], verify output, and tell me what changed."
- "Check CI status for PR [#] and summarize failures."
- "Make this more concise without changing behavior; keep diff minimal."
- "Find existing helpers or patterns before adding new code."
- "Summarize what this block does and why it matters."

## Claude Code usage (Metta workspaces)

![claude usage](richard_claude_usage.png)

A small set of Claude Code sessions is present locally. This likely reflects partial retention or a reset/migration at
some point; older sessions may not be available on disk.

- Project session files scanned: 21
- Sessions detected: 9
- User prompts: 57
- Time span: 2026-01-06 to 2026-01-07
- Questions vs imperatives: 16 questions (28.1%) vs 41 imperatives (71.9%)
- Prompt length: median 16 words
- Prompts with explicit commands: 6 (10.5%)
- Prompts with file paths: 7 (12.3%)

## Limitations

![limitations](richard_limitations.png)

- All categorizations are heuristic (keyword-based), so categories are directional rather than exact.
- Some prompts include large log dumps or CI output, which can skew lexical counts even after filtering.
- Sessions are attributed to workspaces based on `cwd` from session metadata; missing metadata can exclude some prompts.
- Assistant change-size is inferred from file path mentions, which is a proxy, not a direct diff size measurement.
- Claude Code data appears sparse; conclusions about Claude usage should be treated as incomplete unless older logs are
  recovered.

