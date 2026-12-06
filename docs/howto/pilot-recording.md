# How to: the pilot recording and the demo video (one person, one kit, about an hour)

**Owner:** Robert Ashe · **Built by:** Claude Code with Robert, 2026-12-04 · **PR:** #28
**State:** written from the Bench's code and tests; **not yet run on hardware**. The Bench has
only run with its synthetic source so far, so step 2 below is its first real run. If a step
does not behave as written, note what happened and go on: a take that shows a problem is a
result.

**To do the recording, follow `docs/pilot-day.md`**: the same steps as one tick-box runbook,
with the Bench hardware checklist, the firmware step, the photos for the slides and the demo
rehearsal written out. This page explains what each recording is for and how the tables are made.

This replaces the five-person recording campaign in `docs/recording-protocol.md` for the
final report: one teammate, one working kit, about 25 minutes of recordings. It produces the
measurements the paper still lists as not yet measured, and the video the presentation falls
back on if the live demo fails.

| You record | It gives the report | Command that turns it into a table |
|---|---|---|
| 4 block takes (3 sets with rest, one per exercise) | gated vs always-on on our own sensor, with the gate the wearable computed | `formcoach eval gating` |
| the same takes, coach page visible | rep-end to cue latency | `formcoach eval latency` |
| the same takes + 1 idle take | how the public-trained gates do on our sensor; whether the laptop copy of the CNN agrees with the wearable | `formcoach eval transfer` |
| 4 short fault sets | whether the webcam rules fire on a deliberate fault | `formcoach session check`, the take summaries |
| nothing: 1 minute standing in front of the camera | what one frame of pose estimation costs on the laptop (ms, CPU), which turns "frames skipped" into "CPU saved" | `formcoach eval pose-cost` |
| a screen recording of one block take | the fallback demo video | (none; see §5) |

## Battery safety

- Protected cells only; verify polarity with a meter before soldering.
- Charge only through the XIAO's USB-C with the slide switch ON, while attended, on a non-flammable surface. Never charge a swollen, punctured or hot cell.
- Insulate the cell from the XIAO's underside pads (Kapton/foam tape); no screws or sharp edges touching the cell inside the case.
- If a cell is damaged, put it in a metal container away from flammables and dispose of it at a battery drop-off; do not throw it away.

## 1. Set up (native Windows, PowerShell; WSL2 has no camera and no Bluetooth)

```
git checkout main
git pull
uv sync --group dev --extra vision --extra device --extra bench --extra app
uv run formcoach pose fetch-model --model lite
```

- One kit on firmware 1.1.2, charged, antenna clipped on, on your **left wrist**, snug, case
  arrow toward the elbow. Every other kit in the room switched off.
- Laptop webcam 2 to 3 m away, lens between waist and chest height, landscape, facing you.
  Your whole body in frame, hands overhead included. Light in front of you. Only you in frame.
- A second screen or a second browser window for the coach page. It must stay **visible**
  while you record: the cue latency is only measured for cues the coach page showed.
- Light dumbbells, a chair or table to put them on, a glass of water.

## 2. First run: the Bench hardware checklist (10 minutes)

```
uv run formcoach bench --camera 0
```

Work through `docs/howto/bench.md` §9 and tick its boxes. The parts the recordings depend on:

1. The video and skeleton move. (Black video: Ctrl+C, then `--camera 1`.)
2. **Watch** → BLE → **Scan** → **Connect** → **Identify** (the right LED flashes) → set the
   kit label. **Device health** shows fw 1.1.2, about 50 Hz, 0 drops.
3. **Open coach page ↗**, move it to the second screen, press F. Click its sound chip once.
4. Record one 10-rep curl set as a trial (§3, steps 1 to 4, with "Stop 5 s after the gate
   closes" ticked). Keep it. The session check says "no problems", or that both arms are one
   rep short (the gate opened a moment into the first rep; `docs/pilot-day.md` Part 3 shows
   how to confirm it from the take). Open its `meta.json` (`data/team/S1/<id>/`, in the
   clone the Bench runs from; the folder is gitignored) and write down `clock.method` (expect `envelope`),
   `clock.residual_ms` and `summary.latency_ms_median`.

If the watch will not connect or shows no IMU rate, stop here and tell Claude what the link
log says. Everything below except §6 needs the watch.

## 3. The block takes (4 takes, about 4 minutes each)

One take per exercise, in this order: curl, press, raise, squat. Each take is three sets of
ten with real rest between them, because the question is what the gate does at the start of
a set, between sets and after the last one.

For each exercise:

1. Top bar: pick the exercise. Gate source: **Watch**.
2. **Capture**: Subject `S1`, Form `clean`, Arm `both`, Notes `block 3x10 rest 30s` (add the
   camera distance and lens height on the first take). **Start after** 10 s. **Untick** "Stop
   5 s after the gate closes".
3. **● Record set**, walk to your mark, then:

   | Seconds (about) | Do |
   |---|---|
   | 0 to 10 | stand still, arms down |
   | then | **set 1**: 10 reps, both arms, about 3 s per rep, back to the start position each time |
   | 30 s | put the dumbbells down, take a sip of water, walk a few steps, come back, pick them up |
   | then | **set 2**: 10 reps |
   | 30 s | stand, shake out your arms, look at the laptop, do not walk off |
   | then | **set 3**: 10 reps |
   | 10 s | stand still, arms down |

4. **■ Stop**. **True reps**: `30` (per arm; for squat just 30). **Keep take**.
5. Read the check under the panel. A count that is off by a few is a result: keep the take and
   write what you saw in Notes next time. An IMU rate far from 50 Hz or dropped samples means
   the link was poor: move the laptop closer and redo that take.

Count your reps out loud or in your head. If you did 29 or 31, type what you did.

## 4. The fault sets and the idle take (5 short takes)

Same capture settings, but **tick** "Stop 5 s after the gate closes", and one set of 10 per take.
Do the fault on every rep.

| Exercise | Fault, on every rep | Form |
|---|---|---|
| curl | stop when the forearm is horizontal | `partial` |
| press | stop with the elbows clearly bent at the top | `no_lockout` |
| raise | elbows bent about 90 degrees | `bent_elbow` |
| squat | quarter squat | `shallow` |

Then the idle take: exercise `idle`, Form `clean`, untick the auto-stop, record for 2 minutes
while you walk around, pick the weights up and put them down, drink, type on the laptop, then
**■ Stop** and **Keep take** (True reps stays empty).

Only the curl rules have webcam thresholds (provisional, ADR-0033). Press, raise and squat
still use the design thresholds and will probably flag clean reps too; record them anyway.

## 5. The demo video (the fallback if the live demo fails)

Record it as its own short run after the takes, following the 2:30 demo script
(`docs/slides/outline.md` §6; the steps and the script are in `docs/pilot-day.md` Part 7), so
that the narrator can talk over it with the same words and timing, and the block takes stay
clean. It is also the rehearsal at which the demo's fault is chosen. Two recordings at once:

1. **Screen recording of the coach page (this is the one the presentation needs).**
   Click the coach page window, then press **Win + Alt + R** (Xbox Game Bar: it records the
   window in focus, with sound; it shows a small timer). Press Win + Alt + R again to stop.
   The file lands in `Videos\Captures` as an `.mp4`. If Game Bar is disabled on your laptop,
   use the Snipping Tool's video mode (Win + Shift + R) and draw the rectangle around the coach
   page.
2. **Optional: a phone on a tripod or shelf** filming you from the side with the laptop screen
   in view, so the audience sees the wrist unit and the screen together.

What should be in it:

- you standing still, the coach page saying the gate is closed;
- the gate opening as the five clean curls start and the counts rising for both arms;
- the cue for the chosen fault on two or three faulty reps;
- the gate closing after you put the dumbbells down.

Afterwards:

- Trim it to the 2:30 with the Windows Photos or Clipchamp trimmer. Keep the original.
- **Do not put it in the repository** (`*.mp4` is gitignored, and no video of a teammate is
  pushed anywhere). Keep it on the presentation laptop and on a USB stick. You are the person
  in it, so showing it in class is your decision.
- The slides are submitted as a PDF, which cannot play video: put one screenshot of the coach
  page on the demo slide and play the file from the desktop.
- Check before the presentation that it plays on the presentation laptop with the projector
  attached, with sound, without a network connection.

Fallback order on the day: live Bench with the watch → this video → `uv run formcoach bench
--fake` (no hardware at all) → `uv run formcoach demo --source replay --headless`.

## 6. Pose cost on the laptop (1 minute, no kit needed)

Close the Bench first (Ctrl+C in its terminal: only one program can hold the camera), stand
where you stood for the takes, and run:

```
uv run formcoach eval pose-cost --camera 0
```

It reads the camera for 20 s without pose estimation, then 20 s with it, and writes
`reports/pose_cost.md`: frames per second, milliseconds per detection and CPU for each phase.
Nothing is recorded. Stay in frame and move a little (a few slow curls): if the report says a
person was found in fewer than 90 % of the frames, run it again. Plug the laptop in and close
the browser first, so the numbers are the laptop's and not the battery saver's.

## 7. Battery (optional, runs by itself)

Charged kit, switch ON, connected to the Bench or the BLE viewer with the stream running,
on a non-flammable surface where you can see it. Note the start time and the time the link
log says the watch went silent. This is a discharge, not a charge, but stay in the room. Put
the result in the kit's row in `docs/devices.md`.

## 8. Get the takes to the analysis machine and run the tables

`data/team/` is gitignored and stays out of git. Copy the folder from the Windows clone into
the WSL clone, and the pose-cost report with it (adjust the Windows path):

```bash
cp -r /mnt/c/Users/<you>/<path-to-clone>/data/team/S1 data/team/
cp /mnt/c/Users/<you>/<path-to-clone>/reports/pose_cost.md reports/
```

Then, in the WSL clone (it has the training extra, which the `cnn` gate needs):

```bash
uv run formcoach session check data/team/S1/<id>          # per take; also shown at Keep
make eval-pilot
```

`make eval-pilot` runs these three (the first is one line):

```bash
uv run formcoach eval gating --team --gate always_on --gate device --gate cnn --gate energy \
    --preroll 0 --preroll 4 --out reports/gating_pilot.md
uv run formcoach eval latency
uv run formcoach eval transfer
```

`device` replays the gate bit the wearable sent with every sample; `cnn` runs the same model
on the laptop from the recorded samples; `always_on` is the reference. `--team` leaves the
public 30-second fixture out, so the table is our takes only. `--preroll 0 --preroll 4` replays
every gate twice: as the live app ran (no buffer), and with the 4 s frame buffer that the
held-out benchmark chose (`reports/gating_heldout.md`), where the frames from just before the
gate opened are processed too. The takes hold the pose of every frame, so the buffer needs no
new recording. Record the pilot with the live buffer off (the default); the Bench can switch one
on (`docs/howto/bench.md` §4), and the table's `preroll_s` column, not the take, says which
buffer a row was replayed with.

In `reports/gating_pilot.md` read the last table, "All sessions together": per gate and buffer
length, `frames_processed_pct` and, against always-on, `reps_same_pct`, `reps_missed`,
`reps_extra` and `feedback_same_pct`. The first table has the same per take.
`reports/latency.md` is the rep-end to cue delay per take; `reports/transfer.md` is how the
public-trained gates decide on our sensor, and how often the laptop copy of the CNN agrees with
the gate bit the wearable sent. These three and `reports/pose_cost.md` are the tables for the
paper; commit them on a `data/pilot-results` branch (reports only, never `data/team/`).

The labels in `reports/transfer.md` come from the camera (a stretch counts as exercise when
the pose pipeline found reps in it), not from a person marking the video, so read it as
agreement between the wrist and the camera.

## 9. If something goes wrong

| Symptom | What to do |
|---|---|
| Kit not in the scan list | close every other program that talks to it (the BLE viewer, another `formcoach`); switch the kit off and on |
| Coach page shows no cue delay in the summary | the coach page was hidden or minimised; keep it visible on the second screen |
| "device clock restarted" at Keep | the kit rebooted mid-take (battery or switch); keep the take, charge, redo it |
| Counts stop for one arm | that arm left the frame or was hidden by the body; step back, face the camera |
| The Bench window is gone | it stops when its terminal closes; takes already kept are on disk |

Anything else: paste the terminal output and the link log into the session with Claude.
