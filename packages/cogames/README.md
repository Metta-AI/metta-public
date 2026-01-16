# CoGames: A Game Environment for the Alignment League Benchmark

  <a href="https://colab.research.google.com/github/Metta-AI/metta/blob/main/packages/cogames/README.ipynb">
    <img src="https://colab.research.google.com/assets/colab-badge.svg" alt="Open in Colab">
  </a>

CoGames is the game environment for Softmax's
[Alignment League Benchmark (ALB)](https://www.softmax.com/alignmentleague) — a suite of multi-agent games designed to
measure how well AI agents align, coordinate, and collaborate with others (both AIs and humans).

The first ALB game, Cogs vs Clips, is implemented entirely within the CoGames environment. You can create your own
policy and submit it to our benchmark/pool.

## The game: Cogs vs Clips

Cogs vs Clips is a cooperative production-and-survival game where teams of AI agents ("Cogs") work together on the
asteroid Machina VII. Their mission: Produce and protect **HEARTs** (Holon Enabled Agent Replication Templates) by
gathering resources, operating machinery, and assembling components. Success is impossible alone! Completing these
missions requires multiple cogs working in tandem.

<p align="middle">
<img src="assets/cvc-reel.gif" alt="Example Cogs vs Clips">
<br>

There are many mission configurations available, with different map sizes, resource and station layouts, and game rules.
Cogs should refer to their [MISSION.md](MISSION.md) for a thorough description of the game mechanics. Overall, Cogs vs
Clips aims to present rich environments with:

- **Resource management**: Energy, materials (carbon, oxygen, germanium, silicon), and crafted components
- **Station-based interactions**: Different stations provide unique capabilities (extractors, assemblers, chargers,
  chests)
- **Sparse rewards**: Agents receive rewards only upon successfully crafting target items (hearts)
- **Partial observability**: Agents have limited visibility of the environment
- **Required multi-agent cooperation**: Agents must coordinate to efficiently use shared resources and stations, while
  only communicating through movement and emotes (❤️, 🔄, 💯, etc.)

Once your policy is successfully assembling hearts, submit it to our Alignment League Benchmark. ALB evaluates how your
policy plays with other policies in the pool through running multi-policy, multi-agent games. Our focal metric is VORP
(Value Over Replacement Policy), an estimate of how much your agent improves team performance in scoring hearts.

# Get Started

## Step 1: Set up and install

Install [cogames](https://pypi.org/project/cogames/) as a Python package.

```bash
# We recommend using a virtual env
curl -LsSf https://astral.sh/uv/install.sh | sh
uv venv .venv
source .venv/bin/activate

# Install cogames
uv pip install cogames
```

## Step 2: Game tutorial

Play an easy mission in Cogs vs. Clips using `cogames tutorial play`. Follow the instructions given in the terminal,
while you use the GUI to accomplish your first training mission.

## Step 3: Train a simple policy

We'll train a simple starter policy on `training_facility.harvest`. Optional variants to simplify training:

- `lonely_heart` - Simplifies heart crafting to require only 1 of each resource (carbon, oxygen, germanium, silicon,
  energy)
- `heart_chorus` - Provides reward shaping that gives bonuses for gaining hearts and maintaining diverse inventories
- `pack_rat` - Raises all capacity limits (heart, cargo, energy, gear) to 255 so agents never run out of storage space

```bash
# Play an episode of the training_facility.harvest mission with a scripted policy
cogames play -m training_facility.harvest -p class=baseline

# Try the scripted policy on a set of eval missions
cogames run -S integrated_evals -p class=baseline

# Evaluate a candidate policy against a fixed pool (VOR)
cogames pickup -p ./train_dir/my_run:v5 --pool class=baseline --pool class=ladybug

# Train with an LSTM policy on training_facility.harvest
cogames tutorial train -m training_facility.harvest -p class=lstm
```

## Step 4: Learn about missions

Get familiar with different missions in Cogs vs. Clips so you can develop a policy that's able to handle different
scenarios.

Useful commands to explore:

```bash
# List available missions
cogames missions

# Describe a specific mission in detail
cogames missions -m [MISSION]

# List available variants for modifying missions
cogames variants

# List all missions used as evals for analyzing the behaviour of agents
cogames evals

# Evaluate a candidate policy against a fixed pool (VOR)
cogames pickup -p POLICY --pool POOL_POLICY --pool POOL_POLICY

# Shows all policies available and their shorthands
cogames policies

# Authenticate before uploading or checking leaderboard
cogames login

# List available tournament seasons
cogames seasons

# View leaderboard for a season
cogames leaderboard --season SEASON

# View your tournament submissions
cogames submissions
```

# Develop a Policy

A **policy** contains the decision-making logic that controls your agents. Given an observation of the game state, a
policy outputs an action.

CoGames asks that policies implement the `MultiAgentPolicy` interface. Any implementation will work, and we provide two
templates to get you up and running:

- `cogames tutorial make-policy --scripted` gives a starter template for a simple, rule-based script
- `cogames tutorial make-policy --trainable` gives a basic neural-net based implementation that can be trained via
  `cogames tutorial train`

## Play, Train, and Run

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

### `cogames pickup -p [POLICY] --pool [POOL_POLICY]...`

Evaluate a candidate policy against a fixed pool of replacement policies and compute value-over-replacement (VOR).

**Example:**

```bash
cogames pickup -p ./train_dir/my_run:v5 --pool class=baseline --pool class=ladybug
```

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

## Citation

If you use CoGames in your research, please cite:

```bibtex
@software{cogames2025,
  title={CoGames: Multi-Agent Cooperative Game Environments},
  author={Metta AI},
  year={2025},
  url={https://github.com/metta-ai/metta}
}
```
