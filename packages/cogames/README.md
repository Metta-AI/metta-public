# CoGames: A Game Environment for the Alignment League Benchmark

<p align="center">
  <a href="https://pypi.org/project/cogames/">
    <img src="https://img.shields.io/pypi/v/cogames" alt="PyPi version">
  </a>
  <a href="https://pypi.org/project/cogames/">
    <img src="https://img.shields.io/pypi/pyversions/cogames" alt="Python version">
  </a>
  <a href="https://discord.gg/secret-hologenesis">
    <img src="https://img.shields.io/discord/1309708848730345493?logo=discord&logoColor=white&label=Discord" alt="Discord">
  </a>
  <a href="https://deepwiki.com/Metta-AI/cogames">
    <img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki">
  </a>
  <a href="https://colab.research.google.com/github/Metta-AI/metta/blob/main/packages/cogames/README.ipynb">
    <img src="https://colab.research.google.com/assets/colab-badge.svg" alt="Open in Colab">
  </a>

  <a href="https://softmax.com/">
    <img src="https://img.shields.io/badge/Softmax-Website-849EBE?logo=data:image/svg+xml;base64,PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0iVVRGLTgiPz4KPHN2ZyBpZD0iTGF5ZXJfMSIgZGF0YS1uYW1lPSJMYXllciAxIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHhtbG5zOnhsaW5rPSJodHRwOi8vd3d3LnczLm9yZy8xOTk5L3hsaW5rIiB2aWV3Qm94PSIwIDAgNTI5LjIyIDUzNy40NyI+CiAgPGRlZnM+CiAgICA8c3R5bGU+CiAgICAgIC5jbHMtMSB7CiAgICAgICAgY2xpcC1wYXRoOiB1cmwoI2NsaXBwYXRoKTsKICAgICAgfQoKICAgICAgLmNscy0yIHsKICAgICAgICBmaWxsOiBub25lOwogICAgICB9CgogICAgICAuY2xzLTIsIC5jbHMtMywgLmNscy00LCAuY2xzLTUgewogICAgICAgIHN0cm9rZS13aWR0aDogMHB4OwogICAgICB9CgogICAgICAuY2xzLTMgewogICAgICAgIGZpbGw6ICMwZTI3NTg7CiAgICAgIH0KCiAgICAgIC5jbHMtNCB7CiAgICAgICAgZmlsbDogI2JiY2NmMzsKICAgICAgfQoKICAgICAgLmNscy01IHsKICAgICAgICBmaWxsOiAjODU5ZWJlOwogICAgICB9CiAgICA8L3N0eWxlPgogICAgPGNsaXBQYXRoIGlkPSJjbGlwcGF0aCI+CiAgICAgIDxyZWN0IGNsYXNzPSJjbHMtMiIgd2lkdGg9IjUyOS4yMSIgaGVpZ2h0PSI1MzcuNDciLz4KICAgIDwvY2xpcFBhdGg+CiAgPC9kZWZzPgogIDxnIGNsYXNzPSJjbHMtMSI+CiAgICA8cGF0aCBjbGFzcz0iY2xzLTMiIGQ9Ik00MzUuNzksMTY3LjA5YzEuMzksMTQuNzIsMi4yOCwzNS4xNS4wNyw1OS4xOC0yLjc2LDMwLTguNDEsOTEuNDItNTMuMDYsMTQ0Ljg1LTEyLjcxLDE1LjIxLTMxLjUsMzcuMTctNjQuMjcsNTAuNzUtMjAuMSw4LjMzLTM5LjcyLDExLjE0LTU3LjA4LDExLjE0LTI3LjIxLDAtNDguODctNi44OS01OC4xNC0xMC4xOC0yNC4yOC04LjcxLTQ2LjI2LTEzLjg4LTY0LjgyLTE3LjAzLTkuODEtMS42Ny0xNy4yLTIuODktMjcuNTEtMy4zNy01LjMtLjI0LTExLjItLjU4LTE3LjUyLS41OC0xNC45NywwLTMyLjMxLDEuOTEtNDkuNjYsMTEuNTUtNy4yLDQtMjIuMzYsMTEuODItMzMuMjgsMjguNC0yLjMxLDMuNS01LjczLDcuMjYtNy4xLDEzLjE3LS43NywzLjMzLS44Myw2LjQ1LS41NSw5LjE3LDEwLjE4LDE2LjUsMzEuOSwyNS4xLDcwLjMxLDM5Ljc5LDQwLjU4LDE1LjUyLDc2LjQ2LDIzLjA4LDEwMy4zNiwyNy4yLDM5LjYyLDYuMDcsNzAuMjEsNi4yOSw4OC44NSw2LjM1LjY5LDAsMS4zOSwwLDIuMDgsMCw1MS4zMSwwLDg4Ljg1LTUuOTYsOTYuNzQtNy4yNiwyMS4xNS0zLjQ2LDUwLjY1LTguNDUsODYuOC0yMi4zOSwzOS41Mi0xNS4yNCw2Ni42MS0yNS42OCw3Ni4yNS01MC42OSwxLjUtMy44OCw0LjYzLTEzLjQzLTIuODYtNTUuMDctNy41Ny00Mi4xNS0xOC4xMi03My4xOS0xOS42Ny03Ny42OC0yMC45MS02MC43My0zMS4zNy05MS4wOS00Ny4xNS0xMjAuNTktNy4xNi0xMy4zOC0xNC4zNy0yNS40My0yMS44Mi0zNi43MiIvPgogICAgPHBhdGggY2xhc3M9ImNscy01IiBkPSJNNDA1LjgsMTI2LjM4Yy0yLjcsMTQuMTMtNy40MywzMy40Ny0xNi4xOSw1NS4zOS05LjMzLDIzLjMzLTE3LjQzLDQzLjU5LTM2LjExLDYzLjctOS43MywxMC40Ny0zNC4xMSwzNi43LTcwLjQ5LDQwLjg5LTMuMjguMzgtNi40Ny41NS05LjYuNTUtMTUuMjQsMC0yOS4xMy00LjE2LTQ2LjQ4LTkuMzYtMjIuNjQtNi43OC0zMy45OC0xNC4zNy02MS42My0xOS4xOC0xMC4xNy0xLjc3LTE2LjI2LTIuODMtMjQuNTMtMi44M2gtLjM0cy02Mi4zLjIzLTEwOC45MSw2NS4xMmMtLjI4LjM5LS41NS43Ny0uNTUuNzctNy4zMiwxMC44Ny0xMS45MSwyMC44OC0xNC44NiwyOC43OC0yLjU1LDYuNzktMy45NywxMi4yNi01LjU0LDE4LjI3LTEuNiw2LjE1LTIuNzksMTEuNjItNi4zMSwzMS4xNy0xLjE0LDYuMzYtMi42MSwxNC41OS00LjI3LDI0LjI1LDYuNC0xMC45MSwxNy4xMi0yNS45LDM0LjItMzkuMywxNC41OS0xMS40NSwyNy45OC0xNy4xMywzMy4wNi0xOS4xNiwyLjg1LTEuMTMsMTMuNzUtNS4zNSwyOC45NS03LjgsMy45My0uNjMsMTIuMTgtMS44LDIzLjItMS44LDguMTMsMCwxNy43Ny42MywyOC4zLDIuNTgsNi42NywxLjIzLDE2LjYxLDMuMTMsMjguNDEsOC4xNSw0LjAxLDEuNywxMS4yMSw1LjAzLDE4Ljg1LDksNC45MiwyLjU2LDguMzcsNC41MywxNC4xOCw3LjE0LDQuOSwyLjIxLDkuMDMsMy43NiwxMS43OCw0Ljc0LDAsMCwxOS4yMyw2LjM2LDQwLjI0LDYuOTguOTkuMDMsMS45Ni4wNCwyLjkxLjA0LDUuMzQsMCw5LjY4LS4zOSw5LjY4LS4zOSw2LjYtLjI2LDE1LjktMS4xOCwyNi41NS00LjIsMzkuMjUtMTEuMTQsNjEuNDQtNDEuMDMsNzQuMDctNTguMDIsNDkuOTUtNjcuMTksNDcuOTMtMTY3Ljg1LDQ3LjQxLTE4NC43Ny01LjE3LTcuMDItMTAuNDktMTMuODYtMTYuMDItMjAuNyIvPgogICAgPHBhdGggY2xhc3M9ImNscy00IiBkPSJNMjYzLjg1LDBjLS4xNywwLS4zMywwLS40OSwwLTkuNTYuMTMtMTguOTcsMy45OC01MS40NSwzMy4zNC0zNC4xLDMwLjgzLTQ4Ljk2LDQ4LjA2LTQ4Ljk2LDQ4LjA2LTQ1Ljg0LDUzLjEzLTY4Ljc3LDc5LjY5LTkyLjQ4LDEyMS40OS0zMC4zLDUzLjQxLTQ0LjkxLDEwMC4wOS01MS4yMywxMjMuMDItLjU4LDIuMS0xLjE1LDQuMzItMS43Myw2LjcxLDIuMzItNS40OSw0Ljk0LTExLjE5LDcuOS0xNy4wNCwxMy4zOS0yNi40MiwzNi42MS03Mi4yMSw4My45My04OC44NiwxMy41NC00Ljc2LDI1Ljk2LTYuMDYsMzMuNzktNi4zNywxLjQ3LS4wNiwyLjkxLS4wOCw0LjMtLjA4LDI3LjM5LDAsMzguNzMsMTAuODIsNzIsMTguODMsMTUuMjcsMy42NywzMS43OCw3Ljg4LDQ5LjUsNy44OCw5LjM2LDAsMTkuMDYtMS4xNywyOS4xLTQuMjIsMzYuNDktMTEuMDYsNTYuNDQtNDEuMzMsNjMuMjUtNTEuNTMsMTUuMzYtMjMuMDIsMTkuOTUtNDUuMjMsMjEuOS01NS4xNCwyLjQ3LTEyLjU3LDMuMTQtMjMuODUsMy4wNC0zMy4xNC02LjMyLTcuMzUtMTIuOTItMTQuOTEtMTkuODctMjIuODYsMCwwLTE3LjM5LTE5Ljg5LTUxLjk4LTQ5LjQ4QzI4Mi41MSwzLjM5LDI3Mi41LDAsMjYzLjg1LDAiLz4KICA8L2c+Cjwvc3ZnPg==" alt="Softmax website">
  </a>
</p>

The [Alignment League Benchmark (ALB)](https://www.softmax.com/alignmentleague) is a suite of multi-agent games,
designed to measure how well AI agents align, coordinate, and collaborate with others (both AIs and humans).

CoGames is the games environment for ALB. You can use it to:

- create new games
- train agents to play existing ALB games
- submit those agents to the ALB leaderboard

There's one ALB game right now: Cogs vs Clips.

# Quick Start

## Step 1: Install CoGames

Install [cogames](https://pypi.org/project/cogames/) as a Python package.

```bash
pip install cogames
```

<details><summary>Using uv</summary>

```bash
# Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create a virtual environment
uv venv .venv
source .venv/bin/activate

# Install cogames
uv pip install cogames
```

</details>
<details><summary>Using Docker</summary>

```dockerfile
# Ensure Python 3.12 is available
FROM python:3.12-slim

# Ensure C/C++ compiler is available
RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential && \
  rm -rf /var/lib/apt/lists/*

# Install cogames
RUN pip install --no-cache-dir cogames
```

</details>
<details><summary>Using Colab</summary>

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Metta-AI/metta/blob/main/packages/cogames/README.ipynb)

</details>

## Step 2: Play Cogs vs Clips

Play an easy mission in Cogs vs Clips using:

```bash
cogames tutorial play
```

The game will open in a new window, and the terminal will give you instructions to complete training mission.

## Step 3: Submit a policy to the leaderboard

1. Log into the ALB leaderboard with your GitHub account.

   ```bash
   cogames login
   ```

2. Upload one of our starter policies under your name.

   ```bash
   cogames upload --policy "class=cogames.policy.scripted_agent.starter_agent.StarterPolicy" --name "$USER.README-quickstart-starter-policy"
   ```

3. List the seasons currently running.

   ```bash
   cogames seasons
   ```

4. Submit the policy to one of the running seasons.

   ```bash
   cogames submit "$USER.README-quickstart-starter-policy:v1" --season beta
   ```

# Tutorials

To learn more, see:

1. [Creating a Policy](tutorials/01_MAKE_POLICY.md): Creating a custom policy and evaluating it
2. [Training](tutorials/02_TRAIN.md): Training a custom policy and evaluating it
3. [Submitting](tutorials/03_SUBMIT.md): Submitting to the leaderboard and understanding the results

If you want help, or to share your experience, join the Discord.

# About the game

Cogs vs Clips is a cooperative production-and-survival game. Teams of AI agents ("Cogs") work together on the to produce
and protect hearts by:

- gathering resources from "extractors"
- exchanging resources for hearts at "assemblers"
- depositing hearts into the "community chest"
- protecting extractors and assemblers from adversarial agents called "Clips"

Read [MISSION.md](MISSION.md) for a thorough description of the game mechanics.

<p align="center">
  <img src="assets/cvc-reel.gif" alt="Cogs vs Clips reel">
<br>

There are many mission configurations available, with different map sizes, resources, station layouts, and game rules.

Overall, Cogs vs Clips aims to present rich environments with:

- **Resource management**: Energy, materials (carbon, oxygen, germanium, silicon), and crafted components
- **Station-based interactions**: Different stations provide unique capabilities (extractors, assemblers, chargers,
  chests)
- **Sparse rewards**: Agents receive rewards only upon successfully crafting target items (hearts)
- **Partial observability**: Agents have limited visibility of the environment
- **Required multi-agent cooperation**: Agents must coordinate to efficiently use shared resources and stations, while
  only communicating through movement and emotes (❤️, 🔄, 💯, etc.)

# About the tournament

When you submit a policy to the ALB leaderboard, start in qualifying pool. If play well enough by own, go to competiton
pool or whatever its called i output of coagmes seasons command

The ALB leaderboard is currently in the beta "season".

The ALB leaderboard consists of "seasons". Each season

Once you submit a policy to our ALB leaderboard,

Once your policy is successfully assembling hearts, submit it to our Alignment League Benchmark. ALB evaluates how your
policy plays with other policies in the pool through running multi-policy, multi-agent games.

Our focal metric is VORP (Value Over Replacement Policy), an estimate of how much your agent improves team performance
in scoring hearts.

Explain VORP

## Command Reference

Most commands are of the form `cogames <command> -m [MISSION] -p [POLICY] [OPTIONS]`

To specify a `MISSION`, you can:

- Use a mission name from the registry given by `cogames missions`, e.g. `training_facility_1`.
- Use a path to a mission configuration file, e.g. `path/to/mission.yaml`.
- Alternatively, specify a set of missions with `-S` or `--mission-set`.

To specify a `POLICY`, use one of two formats:

**URI format** (for checkpoint bundles):

- Point directly at a checkpoint bundle (directory or `.zip` containing `policy_spec.json`)
- Examples: `./train_dir/my_run:v5`, `./train_dir/my_run:v5.zip`, `s3://bucket/path/run:v5.zip`
- Use `:latest` suffix to auto-resolve the highest epoch: `./train_dir/checkpoints:latest`

**Key-value format** (for explicit class + weights):

- `class=`: Policy shorthand or full class path from `cogames policies`, e.g. `class=lstm` or
  `class=cogames.policy.random.RandomPolicy`.
- `data=`: Optional path to a weights file (e.g., `weights.safetensors`). Must be a file, not a directory.
- `proportion=`: Optional positive float specifying the relative share of agents that use this policy (default: 1.0).
- `kw.<arg>=`: Optional policy `__init__` keyword arguments (all values parsed as strings).

### `cogames play -m [MISSION] -p [POLICY]`

Play an episode of the specified mission.

Cogs' actions are determined by the provided policy, except if you take over their actions manually.

If not specified, this command will use the `noop`-policy agent -- do not be surprised if when you play you don't see
other agents moving around! Just provide a different policy, like `random`.

**Options:**

- `--steps N`: Number of steps (default: 10000)
- `--render MODE`: 'gui' or 'text' (default: gui)
- `--non-interactive`: Non-interactive mode (default: false)

`cogames play` supports a gui-based and text-based game renderer, both of which support many features to inspect agents
and manually play alongside them.

### `cogames tutorial train -m [MISSION] -p [POLICY]`

Train a policy on a mission.

By default, our `stateless` policy architecture will be used. But as is explained above, you can select a different
policy architecture we support out of the box (like `lstm`), or can define your own and supply a path to it.

Any policy provided must implement the `MultiAgentPolicy` interface with a trainable `network()` method, which you can
find in `mettagrid/policy/policy.py`.

You can continue training from a checkpoint bundle (use URI format):

```
cogames tutorial train -m [MISSION] -p ./train_dir/my_run:v5
```

Or load weights into an explicit class:

```
cogames tutorial train -m [MISSION] -p class=path.to.MyPolicy,data=train_dir/run:v5/weights.safetensors
```

Note that you can supply repeated `-m` missions. This yields a training curriculum that rotates through those
environments:

```
cogames tutorial train -m training_facility_1 -m training_facility_2 -p class=stateless
```

You can also specify multiple missions with `*` wildcards:

- `cogames tutorial train -m 'machina_2_bigger:*'` will specify all missions on the machina_2_bigger map
- `cogames tutorial train -m '*:shaped'` will specify all "shaped" missions across all maps
- `cogames tutorial train -m 'machina*:shaped'` will specify all "shaped" missions on all machina maps

**Options:**

- `--steps N`: Training steps (default: 10000)
- `--device STR`: 'auto', 'cpu', or 'cuda' (default: auto)
- `--batch-size N`: Batch size (default: 4096)
- `--num-workers N`: Worker processes (default: CPU count)

### Custom Policy Architectures

CoGames supports torch-based policy architectures out of the box (such as `stateless` and `lstm`). To create your own
trainable policy, run:

```bash
cogames tutorial make-policy --trainable -o my_policy.py
```

This generates a complete working template. See the
[trainable policy template](src/cogames/policy/trainable_policy_template.py) for the full implementation. The key
components are:

- **`MultiAgentPolicy`**: The main policy class that the training system interacts with
- **`AgentPolicy`**: Per-agent decision-making (returned by `agent_policy()`)
- **`network()`**: Returns the `nn.Module` for training (must implement `forward_eval(obs, state) -> (logits, values)`)
- **`load_policy_data()` / `save_policy_data()`**: Checkpoint serialization

To train using your policy:

```bash
cogames tutorial train -m training_facility.harvest -p class=my_policy.MyTrainablePolicy
```

#### Environment API

The underlying environment follows the Gymnasium API:

```python
from cogames.cli.mission import get_mission
from mettagrid import PufferMettaGridEnv
from mettagrid.simulator import Simulator

# Load a mission configuration
_, config = get_mission("machina_1.open_world")

# Create environment
simulator = Simulator()
env = PufferMettaGridEnv(simulator, config)

# Reset environment
obs, info = env.reset()

# Game loop
for step in range(10000):
    # Your policy computes actions for all agents
    actions = policy.get_actions(obs)  # Dict[agent_id, action]

    # Step environment
    obs, rewards, terminated, truncated, info = env.step(actions)

    if terminated or truncated:
        obs, info = env.reset()
```

### `cogames run -m [MISSION] [-m MISSION...] -p POLICY [-p POLICY...]`

Evaluate one or more policies on one or more missions.

We provide a set of eval missions which you can use instead of missions `-m`. Specify `-S` or `--mission-set` among:
`eval_missions`, `integrated_evals`, `spanning_evals`, `diagnostic_evals`, `all`.

You can provide multiple `-p POLICY` arguments if you want to run evaluations on mixed-policy populations.

**Examples:**

```bash
# Evaluate a checkpoint bundle
cogames run -m machina_1 -p ./train_dir/my_run:v5

# Evaluate across a mission set
cogames run -S integrated_evals -p ./train_dir/my_run:v5

# Mix two policies: 3 parts your policy, 5 parts random
cogames run -m machina_1 -p ./train_dir/my_run:v5,proportion=3 -p class=random,proportion=5
```

**Options:**

- `--episodes N`: Number of episodes per mission (default: 10)
- `--action-timeout-ms N`: Timeout per action (default: 250ms)
- `--steps N`: Max steps per episode
- `--format [json/yaml]`: Output results as structured json or yaml (default: None for human-readable tables)

When multiple policies are provided, `cogames run` fixes the number of agents each policy will control, but randomizes
their assignments each episode.

### `cogames make-mission -m [BASE_MISSION]`

Create a custom mission configuration. In this case, the mission provided is the template mission to which you'll apply
modifications.

**Options:**

- `--cogs N` or `-c N`: Number of cogs
- `--width W` or `-w W`: Map width
- `--height H` or `-h H`: Map height
- `--output PATH`: Save to file

Note: If `--cogs`, `--width`, or `--height` are not specified, the values come from the base mission's configuration.

You will be able to provide your specified `--output` path as the `MISSION` argument to other `cogames` commands.

## Policy Submission

### `cogames login`

Authenticate before uploading policies or viewing leaderboards.

### `cogames upload -p [POLICY] -n [NAME]`

Upload a policy to the server.

```
cogames submit -p ./train_dir/my_run:v5 -n my_policy
```

**Options:**

- `--include-files`: Additional files to include (can be specified multiple times)
- `--dry-run`: Validate the policy without uploading

### `cogames seasons`

List available tournament seasons you can submit to.

### `cogames submit [POLICY] --season [SEASON]`

Submit an uploaded policy to a tournament season.

```bash
# Submit latest version of a policy
cogames submit my_policy --season alb-season-1

# Submit a specific version
cogames submit my_policy:v3 --season alb-season-1
```

### `cogames submissions`

View your tournament submissions.

```bash
# View all submissions
cogames submissions

# Filter by season
cogames submissions --season alb-season-1

# Filter by policy (positional argument)
cogames submissions my_policy
```

### `cogames leaderboard --season [SEASON]`

View the leaderboard for a tournament season.

```bash
cogames leaderboard --season alb-season-1
```

When a policy is submitted to a season, it is queued for matches against other policies in that season's pools.

# Command Reference

## Tutorial Commands

### `cogames tutorial play`

Interactive tutorial - learn to play Cogs vs Clips

### `cogames tutorial make-policy`

Create a new policy from a template

| Option              | Description                                | Default        |
| ------------------- | ------------------------------------------ | -------------- |
| `--output`, `-o`    | Output file path                           | `my_policy.py` |
| `--trainable`, `-t` | Create a trainable (neural network) policy | -              |
| `--scripted`, `-s`  | Create a scripted (rule-based) policy      | -              |

### `cogames tutorial train`

Train a policy on a mission

| Option                | Description                                                                      | Default       |
| --------------------- | -------------------------------------------------------------------------------- | ------------- |
| `--mission`, `-m`     | Missions to train on                                                             | -             |
| `--cogs`, `-c`        | Number of cogs (agents)                                                          | -             |
| `--variant`, `-v`     | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -             |
| `--policy`, `-p`      | Policy (URI (bundle dir or .zip) or class=NAME[,data=FILE][,kw.x=val])           | `class=lstm`  |
| `--checkpoints`       | Path to save training data                                                       | `./train_dir` |
| `--steps`, `-s`       | Number of training steps                                                         | `10000000000` |
| `--device`            | Device to train on (e.g. 'auto', 'cpu', 'cuda')                                  | `auto`        |
| `--seed`              | Seed for training RNG                                                            | `42`          |
| `--map-seed`          | MapGen seed base for procedural map layout                                       | -             |
| `--batch-size`        | Batch size for training                                                          | `4096`        |
| `--minibatch-size`    | Minibatch size for training                                                      | `4096`        |
| `--num-workers`       | Number of worker processes (defaults to number of CPU cores)                     | -             |
| `--parallel-envs`     | Number of parallel environments                                                  | -             |
| `--vector-batch-size` | Override vectorized environment batch size                                       | -             |
| `--log-outputs`       | Log training outputs                                                             | -             |

## Gameplay Commands

### `cogames play`

Play a game

| Option               | Description                                                                      | Default      |
| -------------------- | -------------------------------------------------------------------------------- | ------------ |
| `--mission`, `-m`    | Name of the mission                                                              | -            |
| `--cogs`, `-c`       | Number of cogs (agents)                                                          | -            |
| `--variant`, `-v`    | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -            |
| `--policy`, `-p`     | Policy (URI (bundle dir or .zip) or class=NAME[,data=FILE][,kw.x=val])           | `class=noop` |
| `--steps`, `-s`      | Number of steps to run                                                           | `1000`       |
| `--render`, `-r`     | Render mode                                                                      | `gui`        |
| `--seed`             | Seed for simulator/policy RNG                                                    | `42`         |
| `--map-seed`         | MapGen seed base for procedural map layout                                       | -            |
| `--print-cvc-config` | Print Mission config (CVC config) and exit                                       | -            |
| `--print-mg-config`  | Print MettaGridConfig and exit                                                   | -            |
| `--save-replay-dir`  | Directory to save replay. Directory will be created if it doesn't exist. Replay  | -            |

### `cogames train`

No description.

| Option                | Description                                                                      | Default       |
| --------------------- | -------------------------------------------------------------------------------- | ------------- |
| `--mission`, `-m`     | Missions to train on                                                             | -             |
| `--cogs`, `-c`        | Number of cogs (agents)                                                          | -             |
| `--variant`, `-v`     | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -             |
| `--policy`, `-p`      | Policy (URI (bundle dir or .zip) or class=NAME[,data=FILE][,kw.x=val])           | `class=lstm`  |
| `--checkpoints`       | Path to save training data                                                       | `./train_dir` |
| `--steps`, `-s`       | Number of training steps                                                         | `10000000000` |
| `--device`            | Device to train on (e.g. 'auto', 'cpu', 'cuda')                                  | `auto`        |
| `--seed`              | Seed for training RNG                                                            | `42`          |
| `--map-seed`          | MapGen seed base for procedural map layout                                       | -             |
| `--batch-size`        | Batch size for training                                                          | `4096`        |
| `--minibatch-size`    | Minibatch size for training                                                      | `4096`        |
| `--num-workers`       | Number of worker processes (defaults to number of CPU cores)                     | -             |
| `--parallel-envs`     | Number of parallel environments                                                  | -             |
| `--vector-batch-size` | Override vectorized environment batch size                                       | -             |
| `--log-outputs`       | Log training outputs                                                             | -             |

### `cogames run`

Evaluate one or more policies on one or more missions

| Option                | Description                                                                      | Default |
| --------------------- | -------------------------------------------------------------------------------- | ------- |
| `--mission`, `-m`     | Missions to evaluate (supports wildcards, e.g., --mission training_facility.\*)  | -       |
| `--mission-set`, `-S` | Predefined mission set: eval_missions, integrated_evals, spanning_evals, diagnos | -       |
| `--cogs`, `-c`        | Number of cogs (agents)                                                          | -       |
| `--variant`, `-v`     | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -       |
| `--policy`, `-p`      | Policies to evaluate: (URI[,proportion=N] or class=NAME[,data=FILE],proportion=  | -       |
| `--episodes`, `-e`    | Number of evaluation episodes                                                    | `10`    |
| `--action-timeout-ms` | Max milliseconds afforded to generate each action before noop is used by default | `250`   |
| `--steps`, `-s`       | Max steps per episode                                                            | `1000`  |
| `--seed`              | Seed for evaluation RNG                                                          | `42`    |
| `--map-seed`          | MapGen seed base for procedural map layout                                       | -       |
| `--format`            | Output results in YAML or JSON format                                            | -       |
| `--save-replay-dir`   | Directory to save replays. Directory will be created if it doesn't exist. Each r | -       |

### `cogames scrimmage`

Evaluate a single policy controlling all agents (alias of run/eval)

| Option                | Description                                                                      | Default |
| --------------------- | -------------------------------------------------------------------------------- | ------- |
| `--mission`, `-m`     | Missions to evaluate (supports wildcards, e.g., --mission training_facility.\*)  | -       |
| `--mission-set`, `-S` | Predefined mission set: eval_missions, integrated_evals, spanning_evals, diagnos | -       |
| `--cogs`, `-c`        | Number of cogs (agents)                                                          | -       |
| `--variant`, `-v`     | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -       |
| `--policy`, `-p`      | Policies to evaluate: (URI[,proportion=N] or class=NAME[,data=FILE],proportion=  | -       |
| `--episodes`, `-e`    | Number of evaluation episodes                                                    | `10`    |
| `--action-timeout-ms` | Max milliseconds afforded to generate each action before noop is used by default | `250`   |
| `--steps`, `-s`       | Max steps per episode                                                            | `1000`  |
| `--seed`              | Seed for evaluation RNG                                                          | `42`    |
| `--map-seed`          | MapGen seed base for procedural map layout                                       | -       |
| `--format`            | Output results in YAML or JSON format                                            | -       |
| `--save-replay-dir`   | Directory to save replays. Directory will be created if it doesn't exist. Each r | -       |

### `cogames pickup`

Evaluate a candidate policy against a fixed pool and compute VOR

| Option                | Description                                                                      | Default |
| --------------------- | -------------------------------------------------------------------------------- | ------- |
| `--policy`, `-p`      | Candidate policy: URI or class=...                                               | -       |
| `--pool`              | Pool policies (repeatable): URI or class=...                                     | -       |
| `--cogs`, `-c`        | Number of cogs (agents)                                                          | `4`     |
| `--episodes`, `-e`    | Episodes per scenario                                                            | `1`     |
| `--action-timeout-ms` | Max milliseconds afforded to generate each action before noop is used by default | `250`   |
| `--steps`, `-s`       | Max steps per episode                                                            | `1000`  |
| `--seed`              | Base random seed for evaluation                                                  | `50`    |
| `--map-seed`          | Override MapGen seed for procedural maps (defaults to --seed if not set)         | -       |
| `--save-replay-dir`   | Directory to save replays. Directory will be created if it doesn't exist. Each r | -       |

### `cogames replay`

Replay a saved game using MettaScope

| Option        | Description             | Default |
| ------------- | ----------------------- | ------- |
| `replay_path` | Path to the replay file | -       |

### `cogames missions`

List all available missions, or describe a specific mission

| Option               | Description                                                                      | Default |
| -------------------- | -------------------------------------------------------------------------------- | ------- |
| `--mission`, `-m`    | Name of the mission                                                              | -       |
| `--cogs`, `-c`       | Number of cogs (agents)                                                          | -       |
| `--variant`, `-v`    | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -       |
| `--format`           | Output mission configuration in YAML or JSON.                                    | -       |
| `--save`, `-s`       | Save mission configuration to file (YAML or JSON)                                | -       |
| `--print-cvc-config` | Print Mission config (CVC config)                                                | -       |
| `--print-mg-config`  | Print MettaGridConfig                                                            | -       |
| `site`               | Site to list missions for (e.g., training_facility)                              | -       |

### `cogames variants`

List all available mission variants

### `cogames evals`

List all eval missions

### `cogames describe`

Describe a mission and its configuration

| Option            | Description                                                                      | Default |
| ----------------- | -------------------------------------------------------------------------------- | ------- |
| `mission`         | Mission name (e.g., hello_world.open_world)                                      | -       |
| `--cogs`, `-c`    | Number of cogs (agents)                                                          | -       |
| `--variant`, `-v` | Mission variant (can be used multiple times, e.g., --variant solar_flare --varia | -       |

### `cogames make-mission`

Create a new mission configuration

| Option            | Description                            | Default |
| ----------------- | -------------------------------------- | ------- |
| `--mission`, `-m` | Base mission to start configuring from | -       |
| `--cogs`, `-c`    | Number of cogs (agents)                | -       |
| `--width`, `-w`   | Map width                              | -       |
| `--height`, `-h`  | Map height                             | -       |
| `--output`, `-o`  | Output file path (yml or json)         | -       |

### `cogames make-policy`

Create a new policy from a template. Requires either --trainable or --scripted.

| Option              | Description                                | Default        |
| ------------------- | ------------------------------------------ | -------------- |
| `--output`, `-o`    | Output file path                           | `my_policy.py` |
| `--trainable`, `-t` | Create a trainable (neural network) policy | -              |
| `--scripted`, `-s`  | Create a scripted (rule-based) policy      | -              |

### `cogames policies`

Show default policies and their shorthand names

### `cogames validate-policy`

Validate the policy loads and runs a single step

| Option           | Description                                                                     | Default |
| ---------------- | ------------------------------------------------------------------------------- | ------- |
| `policy`         | Policy specification: URI (bundle dir or .zip) or class=NAME[,data=FILE],kw.x=v | -       |
| `--setup-script` | Path to a Python setup script to run before loading the policy                  | -       |

## Tournament Commands

### `cogames login`

Authenticate with CoGames server

| Option            | Description                                | Default                   |
| ----------------- | ------------------------------------------ | ------------------------- |
| `--server`, `-s`  | CoGames server URL                         | `https://softmax.com/api` |
| `--force`, `-f`   | Get a new token even if one already exists | -                         |
| `--timeout`, `-t` | Authentication timeout in seconds          | `300`                     |

### `cogames upload`

Upload a policy to CoGames

| Option                  | Description                                                                     | Default                                        |
| ----------------------- | ------------------------------------------------------------------------------- | ---------------------------------------------- |
| `--policy`, `-p`        | Policy specification: URI (bundle dir or .zip) or class=NAME[,data=FILE],kw.x=v | -                                              |
| `--name`, `-n`          | Policy name for the upload                                                      | -                                              |
| `--init-kwarg`, `-k`    | Policy init kwargs as key=value (can be repeated)                               | -                                              |
| `--include-files`, `-f` | Files or directories to include (can be specified multiple times)               | -                                              |
| `--login-server`        | Login/authentication server URL                                                 | `https://softmax.com/api`                      |
| `--server`, `-s`        | Server URL                                                                      | `https://api.observatory.softmax-research.net` |
| `--dry-run`             | Run validation only without uploading                                           | -                                              |
| `--skip-validation`     | Skip policy validation in isolated environment                                  | -                                              |
| `--setup-script`        | Path to a Python setup script to run before loading the policy                  | -                                              |

### `cogames submit`

Submit an uploaded policy to a tournament season

| Option           | Description                                                            | Default                                        |
| ---------------- | ---------------------------------------------------------------------- | ---------------------------------------------- |
| `policy_name`    | Policy name (e.g., 'my-policy' or 'my-policy:v3' for specific version) | -                                              |
| `--season`       | Tournament season name (required)                                      | -                                              |
| `--login-server` | Login/authentication server URL                                        | `https://softmax.com/api`                      |
| `--server`, `-s` | Server URL                                                             | `https://api.observatory.softmax-research.net` |

### `cogames submissions`

Show your uploaded policies and tournament submissions

| Option           | Description                                                 | Default                                        |
| ---------------- | ----------------------------------------------------------- | ---------------------------------------------- |
| `policy_name`    | Policy name to filter (e.g., 'my-policy' or 'my-policy:v3') | -                                              |
| `--season`       | Filter by tournament season                                 | -                                              |
| `--login-server` | Login/authentication server URL                             | `https://softmax.com/api`                      |
| `--server`, `-s` | Observatory API base URL                                    | `https://api.observatory.softmax-research.net` |
| `--json`         | Print the raw JSON response instead of a table              | -                                              |

### `cogames seasons`

List available tournament seasons

| Option           | Description                                    | Default                                        |
| ---------------- | ---------------------------------------------- | ---------------------------------------------- |
| `--login-server` | Login/authentication server URL                | `https://softmax.com/api`                      |
| `--server`, `-s` | Observatory API base URL                       | `https://api.observatory.softmax-research.net` |
| `--json`         | Print the raw JSON response instead of a table | -                                              |

### `cogames leaderboard`

Show tournament leaderboard for a season

| Option           | Description                                    | Default                                        |
| ---------------- | ---------------------------------------------- | ---------------------------------------------- |
| `--season`       | Tournament season name (required)              | -                                              |
| `--login-server` | Login/authentication server URL                | `https://softmax.com/api`                      |
| `--server`, `-s` | Observatory API base URL                       | `https://api.observatory.softmax-research.net` |
| `--json`         | Print the raw JSON response instead of a table | -                                              |

### `cogames diagnose`

Run diagnostic evals for a policy checkpoint

| Option                | Description                                                                     | Default            |
| --------------------- | ------------------------------------------------------------------------------- | ------------------ |
| `policy`              | Policy specification: URI (bundle dir or .zip) or class=NAME[,data=FILE],kw.x=v | -                  |
| `--mission-set`, `-S` | Eval suite to run for diagnostics                                               | `diagnostic_evals` |
| `--experiments`, `-m` | Specific experiments to run (subset of the mission set)                         | -                  |
| `--cogs`, `-c`        | Agent counts to test (default depends on eval suite)                            | -                  |
| `--steps`             | Max steps per episode                                                           | `1000`             |
| `--repeats`           | Runs per case                                                                   | `3`                |

## Utility Commands

### `cogames version`

Show version information

### `cogames docs`

Print documentation

| Option     | Description            | Default |
| ---------- | ---------------------- | ------- |
| `doc_name` | Document name to print | -       |

# Citation

If you use CoGames in your research, please cite:

```bibtex
@software{cogames2025,
  title={CoGames: Multi-Agent Cooperative Game Environments},
  author={Metta AI},
  year={2025},
  url={https://github.com/metta-ai/metta}
}
```
