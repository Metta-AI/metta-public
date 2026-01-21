# CoGames Tutorial: Submit & View Results

This notebook walks through submitting a policy to the CoGames leaderboard and viewing your results.

## Prerequisites

- Run from the repo root with your virtual environment activated.
- You need a policy checkpoint or script ready to submit.

Optional: confirm the CLI is available:

```bash
cogames --help
```

## Step 1 — Log in

Authenticate before submitting or checking the leaderboard.

```python
!cogames login
```

    [32mAlready authenticated with softmax.com[0m

Expected output (example):

```
Already authenticated with softmax.com
```

## Step 2 — Choose a policy to submit

You can submit either:

- A **checkpoint bundle** (directory or .zip with `policy_spec.json`), or
- A **policy class + weights** using `class=...` and `data=...`.

Examples below use placeholders. Replace them with your actual paths.

Tip: find your run id and checkpoint by listing `./train_dir` and inspecting the latest run folder. For example:

```bash
ls -lt train_dir
ls -lt train_dir/<RUN_ID>/checkpoints
```

Expected output (example):

```text
train_dir/
  176850340101/
  176850219234/
```

What this shows:

- The newest folder name is your `RUN_ID`.

Then, inside that run:

```text
train_dir/176850340101/checkpoints/
  model_000001.pt
  trainer_state.pt
```

What this shows:

- `model_*.pt` is the weights file you can submit with `class=... ,data=...`.

### Option A — Submit a checkpoint bundle

```bash
cogames upload -p ./train_dir/<RUN_ID>/checkpoints/<RUN_ID>:<CHECKPOINT> -n my_policy_name
```

Replace `<RUN_ID>` with your run name and `<CHECKPOINT>` with the checkpoint version.

### Option B — Submit a policy class + weights

```bash
cogames upload -p class=my_policy.MyTrainablePolicy,data=./train_dir/<run_id>/model_000001.pt -n my_policy_name
```

Use this form if your training output is `model_*.pt` (not a bundle).

Tip: Use `--dry-run` first to validate your policy bundle before uploading.

Note: Scores can take a while to appear after submission (pending → scored).

Tip: It can take a while for scores to appear after submission.

## Step 3 — Dry run upload (recommended)

Validate the upload package without sending it.

```bash
cogames upload -p ./train_dir/{RUN_ID}/checkpoints/{RUN_ID}:{CHECKPOINT} -n {POLICY_NAME} --dry-run
```

Expected output (example):

```text
Dry run complete - validation passed, zip created!
```

## Step 4 — Upload policy

Upload the policy bundle to CoGames.

```bash
cogames upload -p ./train_dir/{RUN_ID}/checkpoints/{RUN_ID}:{CHECKPOINT} -n {POLICY_NAME}
```

Expected output (example):

```text
Upload complete: my_policy_name:v1
To submit to a tournament: cogames submit my_policy_name:v1 --season <SEASON>
```

## Step 5 — Submit to a season

Once uploaded, submit the policy version to a season.

Pick a season from the list below, then submit your policy to that season.

```python
!cogames seasons
```

    [3m                               Tournament Seasons                               [0m

     [1mSeason[0m[1m [0m [1m [0m[1mDescription                                [0m[1m [0m [1m [0m[1mPools                  [0m
     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
     [1;36mbeta  [0m[1;36m [0m [37m [0m[37mPolicies start in qualifying; promoted to  [0m[37m [0m [2m [0m[2mqualifying, competition[0m
     [1;36m       [0m [37m [0m[37mcompetition if score meets threshold       [0m[37m [0m [2m                        [0m


```bash
cogames submit {POLICY_NAME} --season {SEASON}
```

Expected output (example):

```text
Submitted successfully!
Submission ID: <uuid>
```

## Step 6 — View your submissions

List your submissions and see when scores appear.

```python
!cogames submissions
```

    [3m                             Your Uploaded Policies                             [0m

     [1mPolicy                                           [0m[1m [0m [1m [0m[1mUploaded        [0m[1m [0m [1m [0m[1mSeasons[0m
     ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
     [1;36myatharth.2026-01-16.test-starter-policy.14:48:00…[0m[1;36m [0m [32m [0m[32m2026-01-16 22:49[0m[32m [0m [37m [0m[37mbeta   [0m
     [1;36mmps_sync_test3[0m[1;2;36m:v4[0m[1;36m                                [0m[1;36m [0m [32m [0m[32m2026-01-07 17:14[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mmps_sync_test3[0m[1;2;36m:v3[0m[1;36m                                [0m[1;36m [0m [32m [0m[32m2026-01-07 13:59[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mmps_sync_test3[0m[1;2;36m:v2[0m[1;36m                                [0m[1;36m [0m [32m [0m[32m2026-01-07 09:17[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mcpu_sync_compare[0m[1;2;36m:v4[0m[1;36m                              [0m[1;36m [0m [32m [0m[32m2026-01-07 08:25[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mcpu_sync_compare[0m[1;2;36m:v3[0m[1;36m                              [0m[1;36m [0m [32m [0m[32m2026-01-07 08:09[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mcpu_sync_compare[0m[1;2;36m:v2[0m[1;36m                              [0m[1;36m [0m [32m [0m[32m2026-01-07 07:53[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mcpu_sync_compare[0m[1;2;36m:v1[0m[1;36m                              [0m[1;36m [0m [32m [0m[32m2026-01-07 07:38[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mmps_sync_test3[0m[1;2;36m:v1[0m[1;36m                                [0m[1;36m [0m [32m [0m[32m2026-01-07 07:27[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v24[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 14:51[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v23[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 12:32[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v22[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 10:13[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v21[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 07:54[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v20[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 05:34[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v19[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 03:15[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v18[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2026-01-01 00:56[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v17[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 22:37[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v16[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 20:18[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v15[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 17:58[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v14[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 15:39[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v13[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 13:20[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v12[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 11:01[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v11[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 08:41[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v10[0m[1;36m        [0m[1;36m [0m [32m [0m[32m2025-12-31 06:22[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v9[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-31 04:03[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v8[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-31 01:43[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v7[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 23:24[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v9[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 21:43[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v6[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 21:05[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v8[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 19:30[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v5[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 18:45[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v7[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 17:17[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v4[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 16:26[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v6[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 15:02[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v3[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 14:06[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v5[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 12:49[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v2[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 11:47[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v4[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 10:34[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-remote-job-2[0m[1;2;36m:v1[0m[1;36m         [0m[1;36m [0m [32m [0m[32m2025-12-30 09:27[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v3[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 08:19[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v2[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 06:03[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test.start-controller[0m[1;2;36m:v4[0m[1;36m     [0m[1;36m [0m [32m [0m[32m2025-12-30 05:16[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test-local-job-1[0m[1;2;36m:v1[0m[1;36m          [0m[1;36m [0m [32m [0m[32m2025-12-30 03:46[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test.start-controller[0m[1;2;36m:v3[0m[1;36m     [0m[1;36m [0m [32m [0m[32m2025-12-30 02:57[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test.start-controller[0m[1;2;36m:v2[0m[1;36m     [0m[1;36m [0m [32m [0m[32m2025-12-30 00:37[0m[32m [0m [37m [0m[37m—      [0m
     [1;36myatharth.2025-12-29.test.start-controller[0m[1;2;36m:v1[0m[1;36m     [0m[1;36m [0m [32m [0m[32m2025-12-29 22:18[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mtest_config.2[0m[1;2;36m:v1[0m[1;36m                                 [0m[1;36m [0m [32m [0m[32m2025-12-04 00:23[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mlocal.yatharth.20251203.154736[0m[1;2;36m:v1[0m[1;36m                [0m[1;36m [0m [32m [0m[32m2025-12-03 23:47[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mtest_config.1[0m[1;2;36m:v1[0m[1;36m                                 [0m[1;36m [0m [32m [0m[32m2025-12-03 23:31[0m[32m [0m [37m [0m[37m—      [0m
     [1;36mlocal.yatharth.20251203.151059[0m[1;2;36m:v1[0m[1;36m                [0m[1;36m [0m [32m [0m[32m2025-12-03 23:11[0m[32m [0m [37m [0m[37m—      [0m


Expected output (example):

```text
Your Submissions
Policy            Created            Avg Score   Version ID
my_policy_name.1  2026-01-10 12:34           —    <uuid>
```

## Step 7 — View the leaderboard

View the leaderboard.

Then run:

```bash
cogames leaderboard --season {SEASON}
```

## Troubleshooting

- **Auth errors**: run `cogames login` again.
- **Module not found**: use `class=...` with a fully qualified path or include the file in submission.
- **Invalid policy path**: ensure `-p` points to an actual bundle or weights file.

## Common submission issues

- **Module not found**: use a fully qualified class path or include the policy file in your submission.
- **Invalid policy path**: ensure `-p` points to an existing bundle or weights file.

## Local vs S3 checkpoints

- Local training usually saves files under `./train_dir/`.
- If you trained in a sandbox or cloud job, you may need to download or reference the S3 bundle.
