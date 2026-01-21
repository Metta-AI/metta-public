# CoGames Tutorial: train

This notebook walks through `cogames tutorial train` with short, beginner-friendly runs.

## Prerequisites

- Run from the repo root with your virtual environment activated.
- If `cogames` is not found, activate `.venv` and retry.

Optional: list missions to choose a different training target:

```bash
cogames missions
```

Optional: confirm the CLI is available:

```bash
cogames --help
```

## Step 1 — Train with the built-in LSTM policy

Use a small `--steps` value for a quick tutorial run. The default is very large.

Tip: the default `--steps` is extremely large; use a small number for quick tutorials. Checkpoint bundles are written
under `./train_dir/<run>/checkpoints/<run>:vX`.

```python
!cogames tutorial train -m training_facility.harvest -p class=lstm --steps 2000
```

    Training on mission: training_facility.harvest

    [33mCUDA not available; falling back to CPU for training.[0m
    INFO - cogames.pufferlib - Auto-adjusting num_envs from 256 to 266 so num_workers=14 divides evenly


    INFO - cogames.pufferlib - Adjusted batch_size from 4096 to 17024 (agents=266, horizon=64, envs/worker=266)
    INFO - cogames.pufferlib - Raising total_timesteps from 2000 to 17024 to keep it >= batch_size


    /Users/yatharth/Documents/softmax/metta/notebook/.venv/lib/python3.12/site-packages/torch/amp/autocast_mode.py:287: UserWarning: In CPU autocast, but the target dtype is not supported. Disabling autocast.
    CPU Autocast only supports dtype of torch.bfloat16, torch.float16 currently.
      warnings.warn(error_message)


    [2J[H[0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0 🐡[0m             [36mCPU: [0m[97m0.0[0m[37m%[0m  [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m10.9[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mParams[0m          245.9K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mSteps[0m                0    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mSPS[0m                  0    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m0[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m0[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mRemaini…[0m   A hair past    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m               a freckle    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m



    [0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0          🐡[0m      [36mCPU:[0m     [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m14.4[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m                                [97m140.0[0m[37m%[0m                                        [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mpolicy_loss[0m      [97m-0.005[0m  [96m│[0m
    [96m│[0m  [37mParams[0m          245.9K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mvalue_loss[0m        [97m0.040[0m  [96m│[0m
    [96m│[0m  [37mSteps[0m            17.0K    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mentropy[0m           [97m5.041[0m  [96m│[0m
    [96m│[0m  [37mSPS[0m              16.3K    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mold_approx_kl[0m     [97m0.003[0m  [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m1[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mapprox_kl[0m         [97m0.005[0m  [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m1[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mclipfrac[0m          [97m0.055[0m  [96m│[0m
    [96m│[0m  [37mRemaini…[0m            [97m0[0m[37ms[0m    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mimportance[0m        [97m1.002[0m  [96m│[0m
    [96m│[0m                            [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mexplained_var…[0m    [97m0.989[0m  [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m

    [0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0         🐡[0m       [36mCPU:[0m     [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m14.4[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m                                [97m140.0[0m[37m%[0m                                        [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m47[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m15[0m[37m%[0m    [37mpolicy_loss[0m      [97m-0.005[0m  [96m│[0m
    [96m│[0m  [37mParams[0m          245.9K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m31[0m[37m%[0m    [37mvalue_loss[0m        [97m0.040[0m  [96m│[0m
    [96m│[0m  [37mSteps[0m            17.0K    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mentropy[0m           [97m5.041[0m  [96m│[0m
    [96m│[0m  [37mSPS[0m                  0    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mold_approx_kl[0m     [97m0.003[0m  [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m1[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m52[0m[37m%[0m    [37mapprox_kl[0m         [97m0.005[0m  [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m1[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m35[0m[37m%[0m    [37mclipfrac[0m          [97m0.055[0m  [96m│[0m
    [96m│[0m  [37mRemaini…[0m   A hair past    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m 7[0m[37m%[0m    [37mimportance[0m        [97m1.002[0m  [96m│[0m
    [96m│[0m               a freckle    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mexplained_var…[0m    [97m0.989[0m  [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 1[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m



    [33mNo checkpoint files found. Check train_dir for saved models.[0m
    [1;32m================================================================================[0m

    [32mTraining complete. Checkpoints saved to: .[0m[32m/[0m[32mtrain_dir[0m

Expected terminal output (example):

```
Training on mission: training_facility.harvest
...progress logs...
Training complete. Checkpoints saved to: ./train_dir
Checkpoint saved to: ./train_dir/<run_id>/model_000001.pt
```

Replace `<run_id>` with your actual run ID from your training output.

Note: To run the checkpoint, use the class+data form with the `-p` flag, e.g.
`-p class=lstm,data=./train_dir/<run_id>/model_000001.pt`.

Common pitfalls:

- If you omit `--steps`, training may run for a very long time.

Troubleshooting:

- Seeing “CUDA not available; falling back to CPU” is fine for local runs.
- Pressing Ctrl‑C stops training and prints resume/play/eval commands.

## Step 2 — Train your own policy (from the template)

First generate the trainable template (if you have not already):

```python
!cogames tutorial make-policy --trainable -o my_trainable_policy.py
```

    [33mWarning: [0m
    [33m/Users/yatharth/Documents/softmax/metta/notebook/packages/cogames/tutorials/[0m[33mmy_t[0m
    [33mrainable_policy.py[0m[33m already exists. Overwriting[0m[33m...[0m


    [32mTrainable policy template copied to: [0m
    [32m/Users/yatharth/Documents/softmax/metta/notebook/packages/cogames/tutorials/[0m[32mmy_t[0m
    [32mrainable_policy.py[0m
    [2mTrain with: cogames tutorial train -m training_facility.harvest -p [0m
    [2;33mclass[0m[2m=[0m[2;35mmy_trainable_policy[0m[2m.MyTrainablePolicy[0m

```python
!cogames tutorial train -m training_facility.harvest -p class=my_trainable_policy.MyTrainablePolicy --steps 2000
```

    Training on mission: training_facility.harvest

    [33mCUDA not available; falling back to CPU for training.[0m
    INFO - cogames.pufferlib - Auto-adjusting num_envs from 256 to 266 so num_workers=14 divides evenly


    INFO - cogames.pufferlib - Adjusted batch_size from 4096 to 4256 (agents=266, horizon=1, envs/worker=266)
    INFO - cogames.pufferlib - Raising total_timesteps from 2000 to 4256 to keep it >= batch_size


    /Users/yatharth/Documents/softmax/metta/notebook/.venv/lib/python3.12/site-packages/torch/amp/autocast_mode.py:287: UserWarning: In CPU autocast, but the target dtype is not supported. Disabling autocast.
    CPU Autocast only supports dtype of torch.bfloat16, torch.float16 currently.
      warnings.warn(error_message)
    [2J[H[0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0 🐡[0m             [36mCPU: [0m[97m0.0[0m[37m%[0m  [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m10.8[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mParams[0m          113.8K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mSteps[0m                0    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mSPS[0m                  0    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m0[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m0[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m  [37mRemaini…[0m   A hair past    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m               a freckle    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m



    [0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0          🐡[0m    [36mCPU: [0m[97m0.0[0m[37m%[0m  [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m10.8[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mpolicy_loss[0m       [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mParams[0m          113.8K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mvalue_loss[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mSteps[0m             4.3K    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mentropy[0m           [97m5.052[0m  [96m│[0m
    [96m│[0m  [37mSPS[0m              29.4K    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mold_approx_kl[0m     [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m1[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mapprox_kl[0m         [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m0[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mclipfrac[0m          [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mRemaini…[0m            [97m0[0m[37ms[0m    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mimportance[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m                            [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mexplained_var…[0m    [97m1.000[0m  [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37magent/inventory.diver…[0m        [97m1.000[0m    [37magent/energy.amount[0m         [97m255.000[0m  [96m│[0m
    [96m│[0m  [37magent/status.max_step…[0m        [97m7.000[0m    [37mgame/tokens_written[0m         [97m313.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.carbon_e…[0m        [97m1.000[0m    [37mgame/objects.germaniu…[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/tokens_dropped[0m           [97m0.000[0m    [37mgame/objects.charger[0m          [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.agent.ag…[0m        [97m1.000[0m    [37mgame/objects.assembler[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.wall[0m           [97m388.000[0m    [37mgame/objects.silicon_…[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/tokens_free_space[0m     [97m1487.000[0m    [37mgame/objects.chest[0m            [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.oxygen_e…[0m        [97m1.000[0m    [37magent/action.change_v…[0m        [97m7.000[0m  [96m│[0m
    [96m│[0m  [37magent/energy.gained[0m         [97m255.000[0m    [37mper_label_rewards/tra…[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mper_label_chest_depos…[0m        [97m0.000[0m    [37mattributes/seed[0m              [97m54.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/map_w[0m             [97m23.000[0m    [37mattributes/map_h[0m             [97m23.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/steps[0m              [97m7.000[0m    [37mattributes/max_steps[0m      [97m10000.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/completion…[0m  [97m1768957161…[0m    [37mtiming_per_epoch/acti…[0m        [97m0.499[0m  [96m│[0m
    [96m│[0m  [37mtiming_per_epoch/acti…[0m        [97m0.000[0m    [37mtiming_per_epoch/acti…[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mtiming_per_epoch/acti…[0m        [97m0.000[0m    [37mtiming_per_epoch/acti…[0m        [97m0.000[0m  [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m

    [0;0H[96m╭──────────────────────────────────────────────────────────────────────────────╮[0m
    [96m│[0m  [96mPufferLib [0m[97m3.0         🐡[0m     [36mCPU: [0m[97m0.0[0m[37m%[0m  [36mGPU: [0m[97m0.0[0m[37m%[0m  [36mDRAM: [0m[97m10.8[0m[37m%[0m  [36mVRAM: [0m[97m0.0[0m[37m%[0m  [96m│[0m
    [96m│[0m [1m                        [0m[1m [0m[1m [0m[1m                       [0m[1m [0m[1m [0m[1m                         [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mSummary[0m[1m [0m[1m [0m[1m [0m[1m       [0m[1;36mValue[0m[1m [0m   [96mEvaluate[0m      [97m0[0m[37ms[0m  [97m81[0m[37m%[0m   [1m [0m[1;36mLosses[0m[1m        [0m[1m [0m[1m [0m[1m  [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37mEnv[0m       [97mcogames.cog…[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m18[0m[37m%[0m    [37mpolicy_loss[0m       [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mParams[0m          113.8K    [37m  Env[0m         [97m0[0m[37ms[0m  [97m60[0m[37m%[0m    [37mvalue_loss[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mSteps[0m             4.3K    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 1[0m[37m%[0m    [37mentropy[0m           [97m5.052[0m  [96m│[0m
    [96m│[0m  [37mSPS[0m                  0    [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mold_approx_kl[0m     [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mEpoch[0m                [97m1[0m    [96mTrain[0m         [97m0[0m[37ms[0m  [97m18[0m[37m%[0m    [37mapprox_kl[0m         [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mUptime[0m              [97m0[0m[37ms[0m    [37m  Forwa…[0m      [97m0[0m[37ms[0m  [97m 4[0m[37m%[0m    [37mclipfrac[0m          [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mRemaini…[0m   A hair past    [37m  Learn[0m       [97m0[0m[37ms[0m  [97m12[0m[37m%[0m    [37mimportance[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m               a freckle    [37m  Copy[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m    [37mexplained_var…[0m    [97m1.000[0m  [96m│[0m
    [96m│[0m                            [37m  Misc[0m        [97m0[0m[37ms[0m  [97m 0[0m[37m%[0m                             [96m│[0m
    [96m│[0m [1m                                     [0m[1m [0m[1m [0m[1m                                     [0m [96m│[0m
    [96m│[0m [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m  [1m [0m[1;36mUser Stats[0m[1m            [0m[1m [0m[1m [0m[1m      [0m[1;36mValue[0m[1m [0m [96m│[0m
    [96m│[0m  [37magent/inventory.diver…[0m        [97m1.000[0m    [37magent/energy.amount[0m         [97m255.000[0m  [96m│[0m
    [96m│[0m  [37magent/status.max_step…[0m        [97m7.000[0m    [37mgame/tokens_written[0m         [97m313.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.carbon_e…[0m        [97m1.000[0m    [37mgame/objects.germaniu…[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/tokens_dropped[0m           [97m0.000[0m    [37mgame/objects.charger[0m          [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.agent.ag…[0m        [97m1.000[0m    [37mgame/objects.assembler[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.wall[0m           [97m388.000[0m    [37mgame/objects.silicon_…[0m        [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/tokens_free_space[0m     [97m1487.000[0m    [37mgame/objects.chest[0m            [97m1.000[0m  [96m│[0m
    [96m│[0m  [37mgame/objects.oxygen_e…[0m        [97m1.000[0m    [37magent/action.change_v…[0m        [97m7.000[0m  [96m│[0m
    [96m│[0m  [37magent/energy.gained[0m         [97m255.000[0m    [37mper_label_rewards/tra…[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mper_label_chest_depos…[0m        [97m0.000[0m    [37mattributes/seed[0m              [97m54.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/map_w[0m             [97m23.000[0m    [37mattributes/map_h[0m             [97m23.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/steps[0m              [97m7.000[0m    [37mattributes/max_steps[0m      [97m10000.000[0m  [96m│[0m
    [96m│[0m  [37mattributes/completion…[0m  [97m1768957161…[0m    [37mtiming_per_epoch/acti…[0m        [97m0.499[0m  [96m│[0m
    [96m│[0m  [37mtiming_per_epoch/acti…[0m        [97m0.000[0m    [37mtiming_per_epoch/acti…[0m        [97m0.000[0m  [96m│[0m
    [96m│[0m  [37mtiming_per_epoch/acti…[0m        [97m0.000[0m    [37mtiming_per_epoch/acti…[0m        [97m0.000[0m  [96m│[0m
    [96m╰──────────────────────────────────────────────────────────────────────────────╯[0m



    [33mNo checkpoint files found. Check train_dir for saved models.[0m
    [1;32m================================================================================[0m

    [32mTraining complete. Checkpoints saved to: .[0m[32m/[0m[32mtrain_dir[0m

Expected terminal output (example):

```
Training on mission: training_facility.harvest
...progress logs...
Training complete. Checkpoints saved to: ./train_dir
Final checkpoint: train_dir/<run>/checkpoints/<run>:vX
```

**Note:** When using the checkpoint in your code, you'll need to use the format `train_dir/<run>` rather than the full
path shown in the output above.

## What to do next

- Play using the saved checkpoint bundle:
  `cogames play -m training_facility.harvest -p class=lstm,data=./train_dir/<run_id>/model_000001.pt`
- Evaluate using the same bundle:
  `cogames eval -m training_facility.harvest -p class=lstm,data=./train_dir/<run_id>/model_000001.pt`

Note: tutorial train writes `model_*.pt` under `./train_dir/<run_id>/`. Use `class=...` + `data=...` to run it.
