# How to: test the main claim (gated vs always-on vision) on whole workouts, with held-out subjects

**Owner:** Christian Byars (gating benchmark) · Rochelle Reyes (rules) · **Built by:** Claude Code with Robert on 2026-12-04 · **PR:** #28
**Checkpoint:** 6 (`docs/00-START-HERE.md`) · **State:** works on real data (MM-Fit, all 21 workouts); our own sensor needs the pilot takes (`docs/howto/pilot-recording.md`)

## 1. Run it (verified 2026-12-04 on Linux/WSL2)

Needs MM-Fit and RecoFit downloaded and converted (`make data`, `make convert`, `make features`)
and the training extra: `uv sync --group dev --extra vision --extra train` (GPU: `--extra train-gpu`).

`make eval-heldout JOBS=8` runs the three commands below in order.

Cut the workouts into exercise blocks (1 minute):

```bash
uv run formcoach data make-sessions
```
```
81 sessions under /home/…/data/processed/mmfit/sessions
```

Run the benchmark. The first run trains ten models (about 20 minutes on a GPU, longer on a
CPU) and keeps them under `models/gating_folds/`; later runs reuse them and take about 15
minutes with 8 workers. **Memory: about 11 GB with `--jobs 8` (1 GB per worker plus 3 GB).**

```bash
uv run formcoach eval gating-heldout --jobs 8
```
```
fold 0: held-out subjects P4, P5
  reusing /home/…/models/gating_folds/fold0
fold 0: forest decisions for 8 sessions
…
replaying 81 sessions x 52 gate runs
        gate  sessions  hours  frames_pct  …  rep_recall_pct  missed  missed_first  …
   always_on        81   5.08       100.0  …           100.0       0             0
      labels        81   5.08        28.2  …            96.2      88            25
      energy        81   5.08        57.4  …            82.2     418            90
          rf        81   5.08        35.7  …            83.9     378           157
    cnn_int8        81   5.08        54.6  …            93.6     151            88
cnn_deployed        81   5.08        47.6  …            93.5     152            95
wrote /home/…/reports/gating_heldout.md
```

Rules with thresholds calibrated on some subjects and judged on the others (1 minute, needs
only MM-Fit):

```bash
uv run formcoach eval rules-heldout
```
```
…
   squat      squat_speed_x2     SQUAT_TOO_FAST   637     0.142857       1.000000         False       0.941915         1.000000            True      0.941915        1.000000           True
wrote /home/…/reports/rules_heldout.md
```

## 2. Where things live

| Path | What it is |
|---|---|
| `src/formcoach/data/sessions.py` | `exercise_blocks`, `build_mmfit_sessions`: workouts → replay sessions at 50 Hz |
| `src/formcoach/eval/gating_heldout.py` | the benchmark: `train_fold`, `forest_decisions`, `replay`, `match_reps`, `session_metrics`, `select_points`, `evaluate`; its docstring defines every column |
| `src/formcoach/eval/rules_eval.py` | `evaluate_heldout`: held-out rule calibration |
| `src/formcoach/app/gate.py` | `CnnGate` (the int8 model run as the firmware runs it), `ScheduleGate` (the ideal gate) |
| `src/formcoach/eval/loso.py` | `subject_folds`: the five groups of held-out subjects, shared by both evaluations |
| `reports/gating_heldout.md`, `reports/gating_heldout_sessions.csv`, `reports/figures/gating_heldout_tradeoff.png` | results (per gate, per exercise, every setting, settings chosen without the test subjects), one row per session and gate run, the trade-off figure |
| `reports/rules_heldout.md` | per-rule pass and detection rates: design, calibrated on the same subjects, calibrated held out |
| `tests/test_gating_heldout.py`, `tests/test_eval_rules_gating.py` | tests (run on the committed fixtures) |
| `data/processed/mmfit/sessions/`, `models/gating_folds/` | derived, gitignored, rebuilt by the commands (194 MB, 3.1 GB) |

## 3. How it works

- A block is the consecutive sets of one exercise with the rest between them and half the pause
  on either side, so the gate is tested on starting, resting and stopping, not only on exercise.
- The ten subjects are dealt into five groups. Each group's blocks are gated by a forest and an
  int8 CNN trained on RecoFit plus the *other* eight subjects (CLAUDE.md rule 8). `cnn_deployed`
  (the flashed model) has seen most subjects and is context only.
- Each block is replayed once with every frame (always-on) and once per gate; the two runs are
  compared rep by rep (overlap of at least half the shorter rep). `labels` is the ideal gate.
- Settings: firmware constants in the main tables; eleven other settings per gate (open after
  1 or 2 windows, close after 6 or 20 s, a frame buffer of 0, 2 or 4 s) under "Operating
  points". The setting quoted in the paper is chosen per fold on the other subjects
  (`select_points`: fewest frames keeping at least 98 % of always-on's reps; the report also
  shows 95, 97 and 99 %, because the 98 % was picked after seeing the table).
- `count_mae` here is not comparable with `reports/rules_validation.md`: here the counter runs
  over a whole block and a rep belongs to the set its midpoint falls in; there it starts fresh
  on each set. `open_delay_s` is the first *processed frame* of a set, so it is only the gate's
  reaction time when there is no frame buffer.
- The forest is loaded once per fold in the main process and its window decisions are handed
  to the workers. Do not load it in workers: 2.5 GB each (ADR-0041).

## 4. Tests

`uv run pytest tests/test_gating_heldout.py tests/test_eval_rules_gating.py` (2 minutes). They
pin: block cutting, the 50 Hz resampling, `CnnGate` against the exported model's predictions,
rep matching, the frame buffer, that shared and precomputed window decisions equal a fresh
gate's, that the operating point is chosen on the other subjects, and that a rule's threshold
never sees the subject it judges. Change `match_reps` or `session_metrics` together with the
column list in the module docstring.

## 5. Could not verify / open questions

- No pose model runs (MM-Fit ships pose, not video), so the cost axis is frames, not CPU. CPU
  per frame comes from `formcoach eval pose-cost` on a laptop (`docs/howto/pilot-recording.md` §6).
- The frame buffer is measured in replay only. The live session has it as an option that is off
  by default (`formcoach bench --preroll 4` or the console's slider; ADR-0046), tested with
  synthetic input and not yet timed on a laptop with a camera. The same buffer runs on our own
  takes with `formcoach eval gating --preroll 4` (ADR-0045): one implementation,
  `formcoach.app.pipeline.run_pipeline(preroll_s=…)`, serves the benchmark and the takes, and
  the live session's is tested to give the same counts as a replay of its take.
- The committed 30 s fixture is at 103 Hz, not 50 Hz, and the replay does not resample, so
  `reports/gating.md`'s model-gate row on the fixture is not valid (ADR-0041, known issue).
- The fold CNNs train for 10 epochs; the flashed model trained longer.
- Even the ideal gate loses 60 press reps with a buffer: MM-Fit's press set boundaries or the
  press counter (see `docs/howto/rules.md` §5) are the suspects; not investigated.

## 6. Next steps for Christian / Rochelle

1. Christian: after the pilot takes exist, run the three commands in
   `docs/howto/pilot-recording.md` §8 and compare `--gate device` with `cnn_deployed` here.
2. Christian: the CNN's false openings (13 to 17 % of idle windows, last table of the report)
   are why it processes 63 % of frames and not 33 %; longer training or a higher decision
   threshold is the next experiment (`--epochs`, then `--retrain`).
3. Rochelle: `reports/rules_heldout.md` lists five rules that do not work on MM-Fit pose even
   calibrated; decide per rule whether it ships, with the worst-fold column in mind.
