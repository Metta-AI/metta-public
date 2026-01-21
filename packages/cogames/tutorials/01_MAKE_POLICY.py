# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.18.1
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # CoGames Tutorial: make-policy
#
# This notebook walks through the two tutorial policy generators: `--scripted` and `--trainable`.
#

# %% [markdown]
# ## COPIED FROM MAIN Step 3: Train a simple policy
#
# We'll train a simple starter policy on `training_facility.harvest`. Optional variants to simplify training:
#
# - `lonely_heart` - Simplifies heart crafting to require only 1 of each resource (carbon, oxygen, germanium, silicon,
#   energy)
# - `heart_chorus` - Provides reward shaping that gives bonuses for gaining hearts and maintaining diverse inventories
# - `pack_rat` - Raises all capacity limits (heart, cargo, energy, gear) to 255 so agents never run out of storage space
#
# ```bash
# # Play an episode of the training_facility.harvest mission with a scripted policy
# cogames play -m training_facility.harvest -p class=baseline
#
# # Try the scripted policy on a set of eval missions
# cogames run -S integrated_evals -p class=baseline
#
# # Train with an LSTM policy on training_facility.harvest
# cogames tutorial train -m training_facility.harvest -p class=lstm
# ```

# %% [markdown]
# ## Step 4: Learn about missions
#
# Get familiar with different missions in Cogs vs. Clips so you can develop a policy that's able to handle different
# scenarios.
#
# Useful commands to explore:
#
# ```bash
# # List available missions
# cogames missions
#
# # Describe a specific mission in detail
# cogames missions -m [MISSION]
#
# # List available variants for modifying missions
# cogames variants
#
# # List all missions used as evals for analyzing the behaviour of agents
# cogames evals
#
# # Shows all policies available and their shorthands
# cogames policies
#
# # Authenticate before uploading or checking leaderboard
# cogames login
#
# # List available tournament seasons
# cogames seasons
#
# # View leaderboard for a season
# cogames leaderboard --season SEASON
#
# # View your tournament submissions
# cogames submissions
# ```

# %% [markdown]
# # Develop a Policy
#
# A **policy** contains the decision-making logic that controls your agents. Given an observation of the game state, a
# policy outputs an action.
#
# CoGames asks that policies implement the `MultiAgentPolicy` interface. Any implementation will work, and we provide two
# templates to get you up and running:
#
# - `cogames tutorial make-policy --scripted` gives a starter template for a simple, rule-based script
# - `cogames tutorial make-policy --trainable` gives a basic neural-net based implementation that can be trained via
#   `cogames tutorial train`

# %%

# %% [markdown]
# ## Prerequisites
#
# - Run from the repo root with your virtual environment activated.
# - If `cogames` is not found, activate `.venv` and retry.
#

# %% [markdown]
# Optional: confirm the CLI is available:
#
# ```bash
# cogames --help
# ```
#

# %% [markdown]
# ## Step 1 — Scripted policy template
#
# The scripted template is a rule-based policy you can edit by hand. It runs immediately with `cogames play` and does not require training.
#

# %%
# !cogames tutorial make-policy --scripted -o my_scripted_policy.py


# %% [markdown]
# Expected output (example):
# ```
# Scripted policy template copied to: /path/to/your/project/my_scripted_policy.py
# Play with: cogames play -m training_facility.harvest -p class=my_scripted_policy.StarterPolicy
# ```
#
# Note: Replace `/path/to/your/project/` with your local repo path.
#

# %% [markdown]
# Common pitfalls:
# - These commands overwrite existing files; use `-o` to choose a new filename.
#

# %% [markdown]
# Run the scripted policy (no training required):
#
# ```bash
# cogames play -m training_facility.harvest -p class=my_scripted_policy.StarterPolicy
# ```
#

# %% [markdown]
# Expected terminal output (example):
# ```
# Playing training_facility.harvest
# Max Steps: 1000, Render: gui
# Initializing Mettascope...
# Episode Complete!
# Steps: <N>
# Total Rewards: [<value>]
# Final Reward Sum: <value>
# ```
#

# %% [markdown]
# ## Step 2 — Trainable policy template
#
# The trainable template defines a neural policy. You edit the model/logic, then train it with `cogames tutorial train`, and run it using the saved weights.
#

# %%
# !cogames tutorial make-policy --trainable -o my_trainable_policy.py


# %% [markdown]
# Expected output (example):
# ```
# Trainable policy template copied to: /path/to/your/project/my_trainable_policy.py
# Train with: cogames tutorial train -m training_facility.harvest -p class=my_trainable_policy.MyTrainablePolicy --steps 2000
# ```
#
# Note: Replace `/path/to/your/project/` with your local repo path.
#

# %% [markdown]
# Common pitfalls:
# - These commands overwrite existing files; use `-o` to choose a new filename.
#

# %% [markdown]
# Train and run the trainable policy:
#
# ```bash
# cogames tutorial train -m training_facility.harvest -p class=my_trainable_policy.MyTrainablePolicy --steps 2000
# cogames play -m training_facility.harvest -p class=my_trainable_policy.MyTrainablePolicy,data=train_dir/<your_run>/checkpoints/<your_run>:v<X>/weights.safetensors  # Replace <your_run> with your actual run name and <X> with the version number from your training output
# ```
#
# Note: Add `--steps` for quick tutorial runs; the default is very large.
#

# %% [markdown]
# Expected terminal output (example):
# ```
# Training on mission: training_facility.harvest
# ...progress logs...
# Training complete. Checkpoints saved to: ./train_dir
# Final checkpoint: train_dir/<run>/checkpoints/<run>:vX
# ```
#

# %% [markdown]
# Expected terminal output (example):
# ```
# Playing training_facility.harvest
# Max Steps: 1000, Render: gui
# Initializing Mettascope...
# Episode Complete!
# Steps: <N>
# Total Rewards: [<value>]
# Final Reward Sum: <value>
# ```
#

# %% [markdown]
# ## Step 3 — Customize your own policy
#
# You can edit the generated policy files to make your own behavior. For scripted policies, change rules directly and run immediately. For trainable policies, modify the model or logic, then retrain and run with the new checkpoint.
#

# %% [markdown]
# ## Summary
# - **Scripted** = rule-based, runs immediately without training.
# - **Trainable** = neural policy, train with `cogames tutorial train`.
#

# %% [markdown]
# ## What to do next
# - **Scripted**: run the `cogames play ...` command printed by the CLI.
# - **Trainable**: run the `cogames tutorial train ...` command printed by the CLI.
#
