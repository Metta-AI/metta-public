# Richard Higgins - Codex usage analysis

This document summarizes local Codex CLI usage across workspaces and provides a deep analysis of session patterns,
intent distribution, prompt structure, and assistant response characteristics. It is intended to capture how I (Richard
Higgins) actually use Codex in day-to-day work.

## Scope and data sources

![scope](richard_scope.png)

- Data source: local Codex CLI session logs under `~/.codex/sessions/2025` and `~/.codex/sessions/2026`.
- Target workspaces (combined set, inferred from `cwd`):
  - `/home/relh`
  - `/home/relh/Code`
  - `/home/relh/Code/TribalPufferLib`
  - `/home/relh/Code/TribalPufferLib/tribal-village`
  - `/home/relh/Code/dummy/metta`
  - `/home/relh/Code/dummy/metta/PufferLib`
  - `/home/relh/Code/dummy/tribal-village`
  - `/home/relh/Code/fourth/tribal-village`
  - `/home/relh/Code/metta`
  - `/home/relh/Code/sliced-kickstarting`
  - `/home/relh/Code/third/metta`
  - `/home/relh/Code/third/tribal-village`
  - `/home/relh/Code/tribal-village`
  - `/home/relh/Code/windy-fork`
  - `/home/relh/Code/work/metta`
  - `/home/relh/Code/work/tribal-village`
- Sessions scanned: 492 session files (all found under those years).
- Sessions matched to these workspaces: 492
- Time span: 2025-09-13 to 2026-01-21 (UTC timestamps from logs).
- Filtering: removed system-injected items (AGENTS instructions, environment context blocks, and internal <user_action>
  payloads).
- Repeated prompts are retained; no de-duplication is applied.
- Character set: non-ASCII characters were stripped to keep this file ASCII-only.

## Executive summary

![exec summary](richard_exec_summary.png)

- Total prompts: 2578 across 492 sessions.
- Questions vs. imperatives: 1535 questions (59.5%) vs 1043 imperatives (40.5%).
- Top intent categories by volume: Git/branch operations (595, 23.1%), Implementation/refactor (509, 19.7%), How-to/questions (507, 19.7%).
- Multi-step directives (has 'and/then' + action verb): 903 (35.0%).
- Prompts with file paths: 1054 (40.9%); with explicit commands: 1093 (42.4%).
- Assistant responses analyzed: 2211 (median 127 words; p90 293).

## Dataset overview

![dataset overview](richard_dataset_overview.png)

- Total user prompts (after filtering): 2578
- Prompt length: median 27.0 words (p25 14, p75 58, p90 118)
- Session length: median 3.0 prompts (mean 6.5, p75 7, p90 18, max 90)
- Short follow-ups (<= 6 words): 183 (7.1%)
- Very short follow-ups (<= 3 words): 59 (2.3%)
- Long prompts (> 200 words): 106 (4.1%)

## Session structure

![session structure](richard_session_structure.png)

Distribution of prompts per session:

| Prompts per session | Sessions |
| ------------------- | -------: |
| <= 1                |      150 |
| <= 2                |      191 |
| <= 3                |      224 |
| <= 5                |      273 |
| <= 8                |      315 |
| <= 13               |      339 |
| <= 21               |      363 |
| <= 34               |      384 |
| > 34                |       10 |

- Interpretation: the modal session is a single prompt, but there is a long tail of multi-step sessions (p90 = 18
  prompts).
- Review mode used in 36 sessions; context compaction in 10 sessions; aborted turns in 141 sessions.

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
| PR review/audit         |   228 |  8.8% |
| PR management/metadata  |    41 |  1.6% |
| Git/branch operations   |   595 | 23.1% |
| Implementation/refactor |   509 | 19.7% |
| Build/run/install       |   275 | 10.7% |
| Tests/CI                |    34 |  1.3% |
| Lint/format             |     6 |  0.2% |
| Debugging/triage        |    17 |  0.7% |
| Docs/copy               |    15 |  0.6% |
| Analysis/research       |    51 |  2.0% |
| How-to/questions        |   507 | 19.7% |
| Ops/workflow            |     2 |  0.1% |
| Other                   |   298 | 11.6% |

## Semantic groupings

![semantic groupings](richard_semantic_groupings.png)

These groupings roll up the fine-grained categories into broader intent clusters:

| Group                        | Included categories                                            | Count | Share |
| ---------------------------- | -------------------------------------------------------------- | ----: | ----: |
| Coordination and code review | PR review/audit, PR management/metadata, Git/branch operations |   864 | 33.5% |
| Change-making                | Implementation/refactor, Docs/copy                             |   524 | 20.3% |
| Execution and validation     | Build/run/install, Tests/CI, Lint/format                       |   315 | 12.2% |
| Debugging and investigation  | Debugging/triage, Analysis/research                            |    68 |  2.6% |
| How-to and workflow          | How-to/questions, Ops/workflow                                 |   509 | 19.7% |
| Other/uncategorized          | Other                                                          |   298 | 11.6% |

## Dominant session archetypes

![dominant archetypes](richard_dominant_archetypes.png)

Dominant category per session (based on most frequent prompt category within the session):

| Dominant category       | Sessions | Share |
| ----------------------- | -------: | ----: |
| PR review/audit         |       93 | 23.6% |
| PR management/metadata  |       11 |  2.8% |
| Git/branch operations   |      134 | 34.0% |
| Implementation/refactor |       68 | 17.3% |
| Build/run/install       |       16 |  4.1% |
| Tests/CI                |        1 |  0.3% |
| Debugging/triage        |        2 |  0.5% |
| Docs/copy               |        1 |  0.3% |
| Analysis/research       |        2 |  0.5% |
| How-to/questions        |       55 | 14.0% |
| Other                   |       11 |  2.8% |

## Workflow flows (category sequences)

![workflow flows](richard_workflow_flows.png)

Common category sequences within multi-prompt sessions (consecutive duplicates collapsed). These labels refer to the
intent categories above: `impl_change` (implementation/refactor), `howto_question` (how-to/questions), `build_run`
(build/run/install), `git_branch` (git/branch operations), and `other` (uncategorized). A 2-step flow means two
successive intent categories in a session; a 3-step flow means three in order. The group-level flows are the same
sequences but using the broader intent clusters. For a visual view of these transitions, see
`docs/ai/richard_flow_dendrogram.png`.

Top 2-step flows:

- Implementation/refactor -> How-to/questions (105), How-to/questions -> Implementation/refactor (100),
  Git/branch operations -> Implementation/refactor (91), Git/branch operations -> How-to/questions (74),
  Git/branch operations -> Other (67), How-to/questions -> Other (67), Other -> How-to/questions (66),
  Implementation/refactor -> Git/branch operations (60), Git/branch operations -> PR review/audit (58),
  Implementation/refactor -> Other (57), How-to/questions -> Git/branch operations (57), Build/run/install ->
  How-to/questions (49)

Top 3-step flows:

- How-to/questions -> Implementation/refactor -> How-to/questions (38), Implementation/refactor -> How-
  to/questions -> Implementation/refactor (32), Git/branch operations -> Implementation/refactor -> How-
  to/questions (24), How-to/questions -> Other -> How-to/questions (21), Git/branch operations -> How-
  to/questions -> Implementation/refactor (18), Git/branch operations -> How-to/questions -> Other (18), Other
  -> How-to/questions -> Implementation/refactor (18), Implementation/refactor -> How-to/questions -> Other
  (17), Git/branch operations -> Implementation/refactor -> Other (16), Implementation/refactor -> Other ->
  Implementation/refactor (16), Git/branch operations -> Implementation/refactor -> Git/branch operations
  (16), Git/branch operations -> Other -> How-to/questions (16)

Group-level flows (intent clusters):

- Coordination and code review -> Change-making -> Coordination and code review (41), How-to and workflow ->
  Change-making -> How-to and workflow (39), Change-making -> How-to and workflow -> Change-making (36),
  Coordination and code review -> Change-making -> How-to and workflow (34), Change-making -> Coordination and
  code review -> Change-making (28), Coordination and code review -> Change-making -> Other/uncategorized
  (25), Coordination and code review -> How-to and workflow -> Other/uncategorized (25), Coordination and code
  review -> How-to and workflow -> Coordination and code review (25), Coordination and code review -> How-to
  and workflow -> Change-making (23), Coordination and code review -> Other/uncategorized -> Coordination and
  code review (23)

## Codebase focus (paths referenced in prompts)

![codebase focus](richard_codebase_focus.png)

This is a proxy for where editing attention concentrates. It is based on file-path mentions inside prompts (repeats
counted), not on actual diffs.

- Prompts with at least one path: 1054 (40.9%)
- Total path mentions: 6567

Top-level directories referenced:

| Directory          | Mentions | Share |
| ------------------ | -------: | ----: |
| tests              |      154 | 24.6% |
| packages           |      145 | 23.2% |
| metta              |      127 | 20.3% |
| agent              |       39 |  6.2% |
| src                |       35 |  5.6% |
| tribal_village_env |       29 |  4.6% |
| train_dir          |       23 |  3.7% |
| recipes            |       21 |  3.4% |
| scripts            |       10 |  1.6% |
| common             |        9 |  1.4% |
| pufferlib          |        5 |  0.8% |
| docs               |        5 |  0.8% |
| app_backend        |        5 |  0.8% |
| notebooks          |        5 |  0.8% |
| data               |        3 |  0.5% |

Within `metta/` (subfolders, counts >= 3):

| Subfolder | Mentions | Share |
| --------- | -------: | ----: |
| rl        |       95 | 74.8% |
| tools     |       17 | 13.4% |
| sim       |        6 |  4.7% |

Within `packages/` (package names, counts >= 2):

| Package        | Mentions | Share |
| -------------- | -------: | ----: |
| mettagrid      |       76 | 52.4% |
| codebot        |       32 | 22.1% |
| cogames        |       23 | 15.9% |
| pufferlib-core |        7 |  4.8% |
| cortex         |        3 |  2.1% |
| alo            |        2 |  1.4% |

## Flow diagrams (ASCII)

![flow diagrams](richard_flow_diagrams.png)

Text-only views of the most common flow patterns:

Top 2-step transitions (tree view):

```
Git/branch operations
├─ Implementation/refactor (91)
├─ How-to/questions (74)
├─ Other (67)
└─ PR review/audit (58)
Implementation/refactor
├─ How-to/questions (105)
├─ Git/branch operations (60)
├─ Other (57)
└─ Build/run/install (45)
How-to/questions
├─ Implementation/refactor (100)
├─ Other (67)
├─ Git/branch operations (57)
└─ Build/run/install (46)
Other
├─ How-to/questions (66)
├─ Implementation/refactor (44)
├─ Git/branch operations (36)
└─ Build/run/install (30)
Build/run/install
├─ How-to/questions (49)
├─ Git/branch operations (45)
├─ Implementation/refactor (42)
└─ Other (24)
```

Top 3-step transitions (path list):

```
How-to/questions -> Implementation/refactor -> How-to/questions (38)
Implementation/refactor -> How-to/questions -> Implementation/refactor (32)
Git/branch operations -> Implementation/refactor -> How-to/questions (24)
How-to/questions -> Other -> How-to/questions (21)
Git/branch operations -> How-to/questions -> Implementation/refactor (18)
Git/branch operations -> How-to/questions -> Other (18)
Other -> How-to/questions -> Implementation/refactor (18)
Implementation/refactor -> How-to/questions -> Other (17)
Git/branch operations -> Implementation/refactor -> Other (16)
Implementation/refactor -> Other -> Implementation/refactor (16)
Git/branch operations -> Implementation/refactor -> Git/branch operations (16)
Git/branch operations -> Other -> How-to/questions (16)
```

Group-level transitions (path list):

```
Coordination and code review -> Change-making -> Coordination and code review (41)
How-to and workflow -> Change-making -> How-to and workflow (39)
Change-making -> How-to and workflow -> Change-making (36)
Coordination and code review -> Change-making -> How-to and workflow (34)
Change-making -> Coordination and code review -> Change-making (28)
Coordination and code review -> Change-making -> Other/uncategorized (25)
Coordination and code review -> How-to and workflow -> Other/uncategorized (25)
Coordination and code review -> How-to and workflow -> Coordination and code review (25)
Coordination and code review -> How-to and workflow -> Change-making (23)
Coordination and code review -> Other/uncategorized -> Coordination and code review (23)
```

## Prompt composition and specificity

![prompt composition](richard_prompt_composition.png)

Heuristic indicators of prompt structure and specificity:

- Multi-step directives (has 'and/then' + action verb): 903 (35.0%)
- Starts with 'can you': 346 (13.4%)
- Starts with 'please': 76 (2.9%)
- Mentions review/audit: 225 (8.7%)
- Mentions diff/compare/vs: 168 (6.5%)
- Mentions run/execute: 533 (20.7%)
- Mentions tests/CI: 254 (9.9%)
- Mentions lint/format: 184 (7.1%)
- Mentions fix: 325 (12.6%)
- Mentions refactor/simplify/cleanup: 256 (9.9%)
- Includes file path or filename: 1054 (40.9%)
- Includes explicit command/tool reference: 1093 (42.4%)
- Includes URL: 64 (2.5%)
- Includes PR reference (#NNNN): 5 (0.2%)
- Includes backticked code/commands: 218 (8.5%)
- Contains error/trace indicators: 144 (5.6%)

## Assistant response analysis

![response analysis](richard_response_analysis.png)

- Total assistant responses: 2211
- Response length: median 127 words (p25 78, p75 204, p90 293)

Response length buckets:

| Response length (words) | Count | Share |
| ----------------------- | ----: | ----: |
| <=10                    |     4 |  0.2% |
| <=25                    |    44 |  2.0% |
| <=50                    |   252 | 11.4% |
| <=100                   |   799 | 36.1% |
| <=200                   |  1642 | 74.3% |
| <=400                   |  2123 | 96.0% |
| >400                    |    88 |  4.0% |

Assistant response content signals:

- Contains code fences: 177 (8.0%)
- Contains diff/patch markers: 0 (0.0%)
- Contains bullet lists: 1576 (71.3%)
- Mentions tests not run: 152 (6.9%)
- Mentions tests run/passed: 74 (3.3%)

Change size proxy (based on number of file paths mentioned in a response):

- Small (0-1 files): 286 (12.9%)
- Medium (2-4 files): 743 (33.6%)
- Large (5+ files): 1182 (53.5%)

Large change responses by dominant session category (top categories):

| Dominant category       | Large responses | Share of large |
| ----------------------- | --------------: | -------------: |
| Git/branch operations   |             415 |          35.1% |
| How-to/questions        |             310 |          26.2% |
| Implementation/refactor |             182 |          15.4% |
| Build/run/install       |             133 |          11.3% |
| PR review/audit         |             108 |           9.1% |

## Assistant failure modes and oversight signals

![failure modes](richard_failure_modes.png)

These counts capture explicit signals in assistant responses (self-reported uncertainty, inability, or incomplete
execution).

- Blocked/permission/sandbox mentions: 136 (6.2%)
- Tool/command failure mentions: 3 (0.1%)
- Uncertainty language: 156 (7.1%)
- Explicit mistake signals: 47 (2.1%)
- Apologies: 5 (0.2%)
- Tests not run: 152 (6.9%)
- Clarification requests: 5 (0.2%)

Interpretation: these are lower-bound indicators of oversight or friction because they rely on explicit self-reporting
in text. Actual misses are likely higher than these counts suggest.

## Category transitions within sessions

![category transitions](richard_category_transitions.png)

Most common transitions between prompt categories in multi-prompt sessions:

- Implementation/refactor -> How-to/questions (105), How-to/questions -> Implementation/refactor (100),
  Git/branch operations -> Implementation/refactor (91), Git/branch operations -> How-to/questions (74),
  Git/branch operations -> Other (67), How-to/questions -> Other (67), Other -> How-to/questions (66),
  Implementation/refactor -> Git/branch operations (60), Git/branch operations -> PR review/audit (58),
  Implementation/refactor -> Other (57), How-to/questions -> Git/branch operations (57), Build/run/install ->
  How-to/questions (49)

## Temporal trends

![temporal trends](richard_temporal_trends.png)

Prompt and session volume by month:

| Month   | Prompts | Sessions |
| ------- | ------: | -------: |
| 2025-09 |     927 |      125 |
| 2025-11 |     453 |      108 |
| 2025-12 |     776 |       93 |
| 2026-01 |     422 |       68 |

- Note: 2026 data currently covers January only, so year-over-year comparisons are not like-for-like.

## Lexical themes (filtered prompts only)

![lexical themes](richard_lexical_themes.png)

Lexical analysis was run on prompts <= 200 words to reduce skew from log dumps and large pasted outputs.

Top unigrams:

- the (3449), to (2577), and (2002), we (1909), can (1341), this (1288), you (1245), in (1065), a (1060), that (1042), run (1035), metta (992), i (950), our (882), is (880), of (863), it (848), for (832), py (619), or (603)

Top bigrams:

- can you (760), type annotations (348), i think (263), can we (253), user instructions (232), before committing (232), annotations to (232), want to (218), workspace metta (207), in the (203), our branch (199), of the (194), py line (194), line in (194), file workspace (188), metta rl (182), we can (180), uv run (162), in this (150), run the (150)

## Tool and command mentions

![tool mentions](richard_tool_mentions.png)

Commands/tools referenced in prompts (keyword match):

- git: 157, python: 195, uv: 217, gt: 6, gh: 16, wandb: 32, docker: 1, bazel: 2, pip: 16, tmux: 13, npm: 0

## Common prompt openers

![prompt openers](richard_prompt_openers.png)

Top first words across prompts (alphabetic only):

- can (464), i (216), great (128), user (123), we (96), review (91), please (76), hi (74), this (61), metta (55), let (45), file (44), do (43), what (40), is (40), lets (39), are (39), no (29), how (29), okay (27)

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

- Project session files scanned: 65
- Sessions detected: 20
- User prompts: 122
- Time span: 2025-11-22 to 2025-11-23
- Questions vs imperatives: 79 questions (64.8%) vs 43 imperatives (35.2%)
- Prompt length: median 28.5 words
- Prompts with explicit commands: 57 (46.7%)
- Prompts with file paths: 55 (45.1%)

## Limitations

![limitations](richard_limitations.png)

- All categorizations are heuristic (keyword-based), so categories are directional rather than exact.
- Some prompts include large log dumps or CI output, which can skew lexical counts even after filtering.
- Sessions are attributed to workspaces based on `cwd` from session metadata; missing metadata can exclude some prompts.
- Assistant change-size is inferred from file path mentions, which is a proxy, not a direct diff size measurement.
- Claude Code data appears sparse; conclusions about Claude usage should be treated as incomplete unless older logs are
  recovered.
