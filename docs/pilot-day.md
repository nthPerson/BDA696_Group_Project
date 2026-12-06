# Pilot day: one runbook, from `git pull` to the tables and the demo video

**For:** Robert Ashe · **Written:** 2026-12-05 by Claude Code with Robert · **State:** written
from the code and its tests; **the Bench has not run on real hardware yet**, so Part 3 is its
first real run. If a step does not behave as written, note what happened in the sheet at the
end and go on. A take that shows a problem is still a result.

Follow this top to bottom and tick the boxes. It needs one working kit, the Windows laptop
with its webcam, and about two hours. Nothing else has to be open: every command is here.
The reasons behind each recording are in `docs/howto/pilot-recording.md`; the Bench itself is
described in `docs/howto/bench.md`.

## What you will have at the end

| Result | Who is waiting for it |
|---|---|
| The Bench verified with a real kit and webcam | the live demo (slide 13) |
| 9 takes under `data/team/S1/` | the paper's seven open measurements; slide 9 and 12 (our own wearable) |
| The frame buffer checked on hardware, and the demo command decided | the live demo: with it, the first rep of a set is counted (ADR-0046) |
| A 2:30 screen recording that follows the demo script | the fallback if the live demo fails |
| The demo exercise and the one fault to show, chosen | the demo script |
| A photo of the wearable on a wrist, one of it opened, a screenshot of the coach page | slides 1 and 6 |
| `reports/pose_cost.md` | "frames skipped" turned into "CPU saved" (paper Section 7.6) |
| `reports/gating_pilot.md`, `reports/latency.md`, `reports/transfer.md` | paper Sections 7.6 and 7.7, Tables 10 and 10b |

| Part | What | Time |
|---|---|---|
| 0 | Before you start | 10 min |
| 1 | Windows clone and firmware | 15 min |
| 2 | Room | 5 min |
| 3 | First run of the Bench on hardware | 15 min |
| 4 | Photos and the screenshot | 5 min |
| 5 | Four block takes | 20 min |
| 6 | Four fault sets and the idle take | 10 min |
| 6b | Frame buffer check | 15 min |
| 7 | Demo rehearsal and the fallback video | 10 min |
| 8 | Pose cost | 2 min |
| 9 | Shut down, copy, run the tables | 15 min |

## Battery safety

- Protected cells only; verify polarity with a meter before soldering.
- Charge only through the XIAO's USB-C with the slide switch ON, while attended, on a non-flammable surface. Never charge a swollen, punctured or hot cell.
- Insulate the cell from the XIAO's underside pads (Kapton/foam tape); no screws or sharp edges touching the cell inside the case.
- If a cell is damaged, put it in a metal container away from flammables and dispose of it at a battery drop-off; do not throw it away.

## Part 0. Before you start

- [ ] Nothing to merge: `main` has everything up to pull request **#32** (the frame buffer).
  The `git pull` in Part 1 brings it to the laptop.
- [ ] Charge the kit you will use, following the battery rules above. Stay with it.
- [ ] Gather: the kit with its antenna clipped on, a USB-C data cable, light dumbbells, a
  chair or table to put them on, a glass of water, a second screen (or room for a second
  browser window), your phone for the photos.
- [ ] Switch every other kit in the room off.

## Part 1. Windows clone and firmware (PowerShell, in the repository folder)

WSL2 has no camera and no Bluetooth, so the recording runs on native Windows.

**Run `uv` in this folder from PowerShell only, never from a WSL shell** (a path like
`/mnt/c/Users/...`). `uv` keeps one environment per clone, in `.venv`, and builds it for the
system it runs on: one `uv run` from WSL replaces the Windows environment with a Linux one that
has none of the extras, and PowerShell then cannot remove it (`failed to remove file
...\.venv\lib64: Access is denied`). The fix is in "If something goes wrong" below. The WSL
steps of Part 9 belong in a separate clone inside WSL (under `~`), not in this folder.

- [ ] Update the clone and install what the Bench needs:

  ```powershell
  git checkout main
  git pull
  uv sync --group dev --extra vision --extra device --extra bench --extra app
  uv run formcoach pose fetch-model --model lite
  ```

- [ ] `uv run formcoach bench --help` lists `--preroll`. If it does not, the clone is older
  than pull request #32: `git pull` again (Part 6b needs it; no new `uv sync` is required).
- [ ] Check the laptop's clock resolution and write it in the sheet (it may say about 15.6 ms):

  ```powershell
  uv run python -c "import time; print(time.get_clock_info('monotonic'))"
  ```

- [ ] **Firmware.** The Bench expects firmware 1.1.2. K5 has it; K1 to K4 are on 1.1.0 or
  1.1.1 (`docs/devices.md`). If your kit is not on 1.1.2, plug it in over USB-C and flash it:

  ```powershell
  uvx platformio device list
  uvx platformio run -d firmware -e xiao_esp32s3 -t upload --upload-port COM5
  ```

  The first command shows the port (look for VID:PID `2886:0056`); use it in place of
  `COM5`. If the upload fails, hold BOOT, tap RESET, release BOOT, and run it again.
  After flashing, the kit advertises as `FormCoach-` plus the last four characters of its
  MAC. Unplug the cable before you put the kit on. Write the kit and the new firmware
  version in the sheet; `docs/devices.md` gets updated from it afterwards.

## Part 2. Room

- [ ] Kit on your **left wrist**, snug, the case arrow pointing toward the elbow, switch ON.
- [ ] Webcam 2 to 3 m from where you stand, lens between waist and chest height, landscape,
  facing you. Your whole body is in frame with your hands overhead. Light in front of
  you, not behind. Nobody else in frame.
- [ ] Mark the spot you stand on (tape or a shoe). Measure the camera distance and lens
  height and write them in the sheet.
- [ ] Laptop plugged in. Close other programs that use the camera or Bluetooth (Teams, Zoom,
  the BLE viewer, another `formcoach`).

## Part 3. First run of the Bench on hardware

```powershell
uv run formcoach bench --camera 0
```

It prints `FormCoach Bench (camera 0): http://localhost:8010/lab` and opens the lab console.

- [ ] The video and the skeleton move. (Black video: Ctrl+C, then `--camera 1`.)
- [ ] **Watch** → BLE → **Scan**: the kit is listed with a signal strength. **Connect**.
- [ ] **Device health** shows firmware 1.1.2, about 50 Hz, 0 drops.
- [ ] **Identify** flashes your kit's LED. Set the row's **kit label** (K1 to K6).
- [ ] Switch the kit off and on again: the link log shows silent, then linked.
- [ ] **Open coach page ↗**. Drag it to the second screen and press F for full screen. Click
  its sound chip once (browsers block sound until a click).
- [ ] From your mark, 2.5 m away: the counts, the cue and the three state words are readable.
- [ ] Raise your left arm: the L count and the left-arm highlight are on the left of the
  screen, on both pages.
- [ ] Top bar: exercise **curl**. Gate source: **Watch**. Stand still: the gate is closed.
  Curl a few times: the gate opens and both counts rise. Put the weights down: the gate
  closes after about 6 seconds.
- [ ] **Trial take.** In **Capture**: Subject `S1`, Form `clean`, Arm `both`, Notes `trial`,
  **Start after** 10 s, **tick** "Stop 5 s after the gate closes". **● Record set**, walk
  to your mark, 10 curls, weights down. It stops by itself. **True reps** `10`,
  **Keep take**.
- [ ] Read the session check under the panel and copy it into the sheet. Two results are
  fine, carry on with either:
  - "✓ Session check: no problems".
  - One rep short on **both** arms: `left arm reps 9 != expected 10` and the same line for
    the right arm. The camera only counts while the gate is open, and the watch opens the
    gate a moment into the first rep, so that rep is not counted. This is what the block
    takes measure and what the frame buffer (Part 6b) is for. The take is good.

  Paste the lines into the session with Claude if the count is more than two short, if the
  two arms differ, or if the check names the IMU rate or dropped samples.
- [ ] Find the take's folder. The page shortens its path: hover over it to read the whole
  path. The folder is in the clone the Bench was started from, on this laptop: `dir
  data\team\S1` in a PowerShell window in that clone lists it. `data\team\` is gitignored,
  so `git status` never shows a take and no take is ever pushed. A take is not in the WSL
  clone, and not on any other computer, until Part 9 copies it.
- [ ] Open `data\team\S1\<id>\meta.json` and write three values in the sheet:
  `clock.method` (expect `envelope`), `clock.residual_ms`, `summary.latency_ms_median`.
- [ ] In a second PowerShell window, replay the take. Its per-arm reps and faults are the
  ones the review summary showed:

  ```powershell
  uv run formcoach demo --session data\team\S1\<id> --headless
  ```
- [ ] Only if the check said a rep was missing: ask the take where the rep went (a few
  seconds, no camera or watch needed; the take holds the pose of every frame).

  ```powershell
  uv run formcoach eval gating --session data\team\S1\<id> --gate always_on --gate recorded --preroll 0 --preroll 4 --out "$env:TEMP\trial_gating.md"
  ```

  It prints three rows. `reps` counts both arms together, so ten curls with both arms are 20.

  | Row | What it is |
  |---|---|
  | `always_on` | pose on every frame, no gate |
  | `recorded`, `preroll_s` 0 | the watch's gate as it was in the take (what you saw) |
  | `recorded`, `preroll_s` 4 | the same gate with a 4 s frame buffer |

  `recorded` two below `always_on`: the gate cost the first rep on both arms, as expected;
  if the last row is higher again, the buffer recovers it. `always_on` at 19: the counter
  learns your range of motion from the first movement after a reset, so it can miss the
  first rep of a take on one arm even with the camera on. That is known, carry on.
  `always_on` at 18 or lower is a tuning matter (framing, thresholds): paste the three rows
  into the session with Claude before the block takes.

**If the watch will not connect or shows no IMU rate, stop here** and paste the link log and
the terminal output into the session with Claude. Everything below except Part 8 needs the
watch. The table at the end lists the common causes.

## Part 4. Photos and the screenshot (for slides 1 and 6)

- [ ] Phone photo: the wearable on your wrist, plain background, landscape.
- [ ] Phone photo: the wearable opened, board and cell visible, on a table. Do not bend or
  press on the cell.
- [ ] Screenshot of the coach page during a set, with the gate open, counts and a cue
  showing (Win + Shift + S, or take it from the Part 7 video afterwards).
- [ ] Optional: screenshot of the lab console with the strip charts moving.

Keep these outside the repository (for example `Pictures\FormCoach`). The coach page shows
your camera image, so whether a picture with you in it goes on a slide is your decision.

## Part 5. The four block takes (about 4 minutes each)

One take per exercise, in this order: **curl, press, raise, squat**. Each is three sets of
ten with real rest between them, because the question is what the gate does at the start of
a set, between sets and after the last one. Keep the coach page **visible** the whole time:
the delay of a cue is only measured for cues the coach page showed.

Record every take of Parts 5 and 6 with the frame buffer **off**: in the tuning panel,
**Frame buffer → Length** reads `0.0 s` (it does unless you moved it). The tables replay the
takes with and without a buffer afterwards, so nothing is lost.

For each exercise:

- [ ] Top bar: pick the exercise. Gate source: **Watch**.
- [ ] **Capture**: Subject `S1`, Form `clean`, Arm `both`, Notes `block 3x10 rest 30s` (on the
  first take add the camera distance and lens height). **Start after** 10 s. **Untick**
  "Stop 5 s after the gate closes".
- [ ] **● Record set**, walk to your mark, then:

  | About | Do |
  |---|---|
  | 10 s | stand still, arms down |
  | set 1 | 10 reps, both arms, about 3 s per rep, back to the start position each time |
  | 30 s | put the dumbbells down, sip of water, walk a few steps, come back, pick them up |
  | set 2 | 10 reps |
  | 30 s | stand, shake out your arms, look at the laptop, do not walk off |
  | set 3 | 10 reps |
  | 10 s | stand still, arms down |

- [ ] **■ Stop**. **True reps** `30` (per arm; for squat just 30). **Keep take**.
- [ ] Read the check under the panel and tick the exercise in the sheet.

Count your reps. If you did 29 or 31, type what you did. A count on the screen that is off
by a few is a result: keep the take and say what you saw in the sheet. With three sets, up
to one rep short per set on both arms (27 to 29 of 30) is the gate opening a moment into
each set's first rep (Part 3). An IMU rate far from
50 Hz, or dropped samples, means the link was poor: move the laptop closer and redo that take.

## Part 6. The four fault sets and the idle take

Same capture settings, but **tick** "Stop 5 s after the gate closes", one set of 10 per take,
the fault on every rep. **True reps** `10`.

| | Exercise | Fault, on every rep | Form |
|---|---|---|---|
| [ ] | curl | stop when the forearm is horizontal | `partial` |
| [ ] | press | stop with the elbows clearly bent at the top | `no_lockout` |
| [ ] | raise | elbows bent about 90 degrees | `bent_elbow` |
| [ ] | squat | quarter squat | `shallow` |

- [ ] **Idle take.** Exercise `idle`, Form `clean`, **untick** the auto-stop. Record 2 minutes
  while you walk around, pick the weights up and put them down, drink, type on the laptop.
  **■ Stop**, **Keep take** (True reps stays empty).

Only the curl rules have webcam thresholds so far (provisional, ADR-0033). Press, raise and
squat still use the design thresholds and will probably flag clean reps too. Record them
anyway; note in the sheet which cue each fault set showed.

## Part 6b. Frame buffer check (decides the demo command)

The gate opens a moment after a set starts, so without a buffer the first rep is often not
counted. The frame buffer (ADR-0046, `docs/howto/bench.md` §4) keeps the last seconds of
camera frames while the gate is closed and counts them when it opens. It passes its tests but
**has not run with a camera, a person and a kit**. This part finds out three things: does it
count the first rep, does the laptop keep its frame rate while the counters catch up, and
does it count movement that is not a rep (picking the weights up).

Nothing is kept here: **do not press Record set**. During a recording pose runs on every
frame, which hides the part that needs checking.

You cannot read the laptop from your mark while you curl, so record the screen and read the
numbers from the recording.

> **Decided on 2026-12-05 (ADR-0047): the Bench starts with a 2 s buffer.** Robert tried the
> slider by hand: 2 s counted the first rep with no visible slowdown, 4 s made the video
> stutter. Replays of the block takes agree (2 s gives back every first curl and counts nothing
> in the rests; 4 s also counts picking the weights up). The steps below were not run in
> full, so there are no frame-rate or memory numbers. Run them only if you want those
> numbers; use `2.0 s` where they say `4.0 s`.

- [ ] The Bench is still running from Part 6, the watch linked. Exercise **curl**, gate
  source **Watch**. Put the dumbbells on the chair.
- [ ] Click the **lab console** window and press **Win + Alt + R** to record it. (You are in
  the picture: the file stays on this laptop, like the demo video.)

**A. Buffer off** (Frame buffer → Length at `0.0 s`)

- [ ] **Reset counters**. Then three sets, without touching the laptop in between:

  | About | Do |
  |---|---|
  | 10 s | pick the dumbbells up, stand still, arms down, until the top bar says **○ Gate closed** |
  | set | 5 curls, both arms, about 3 s per rep, starting straight from standing still |
  | 10 s | stand still, arms down (the gate closes after about 6 s) |

  Do this three times. The counts should end at 15 per arm.

**B. Buffer on**

- [ ] Drag **Frame buffer → Length** to `4.0 s`. The picture may hitch once for a moment:
  the second pose detector is being loaded.
- [ ] **Reset counters**, then the same three sets of 5.

**C. Movement that is not a rep** (buffer still at `4.0 s`)

- [ ] **Reset counters**. Dumbbells on the chair, stand still until the gate is closed.
- [ ] Pick the dumbbells up from the chair, stand still for 2 or 3 seconds, then 5 curls.
- [ ] Stand still until the gate is closed, take one step to the side and back, then put the
  dumbbells down on the chair.
- [ ] Press **Win + Alt + R** to stop the recording.

**Read the recording** (`Videos\Captures`; pause and step through it) and fill in the sheet:

- [ ] The counts per arm at the end of A, of B and of C. Expected: B is 15 and 15; A is lower
  by the first reps the gate missed; C is 5 and 5.
- [ ] In B, each time the top bar turns to **● Gate open**: the lowest number in `source: camera 0 · NN
  fps` (top bar, right) over the next 3 seconds, and whether the picture freezes or jumps.
- [ ] In B: how many seconds after **● Gate open** appears the counts are right for the reps
  done so far (about 2 s expected).
- [ ] Open Task Manager → Details → `python.exe` while the buffer is on and the gate has been
  closed for 10 s: note the memory (about 330 MB more than with the buffer off is expected).

**Decide.**

| What you saw | Then |
|---|---|
| B counted 15 and 15, or at least more than A; the frame rate stayed at about 20 or above and recovered within about 3 s; no freeze; C counted 5 and 5 | **Use it.** Leave the slider at `4.0 s` for Part 7. On demo day start the Bench with `uv run formcoach bench --camera 0 --preroll 4`. Do not press the tuning panel's **Reset**: it sets the buffer back to 0 (**Reset counters** is fine) |
| B counted no more than A | The gate was not late here, so the buffer has nothing to recover. Set the slider back to `0.0 s`; the demo runs as before |
| The picture froze, the frame rate fell far below 20, or the counts came many seconds late | Set the slider back to `0.0 s` and paste the numbers to Claude: how many held frames are worked off per camera frame is one setting |
| C counted a rep that was not a curl (picking up, the step, putting down) | Try `2.0 s` and repeat C. If that is clean and still counts the first rep in a set of 5, use `--preroll 2`; otherwise leave it off |

Write the decision in the sheet. Whatever it is, Parts 5 and 6 stand: their takes were
recorded without the buffer.

## Part 7. Demo rehearsal and the fallback video

This is the 2:30 demo from `docs/slides/outline.md` §6, done once for practice and recorded
from the screen. If the live demo fails in class, the narrator talks over this recording with
the same script.

Rehearse and record with the setup the demo will use:

- [ ] Laptop plugged in; the console reads about 30 fps.
- [ ] **Frame buffer → Length** reads `2.0 s` (the Bench starts with it; `git pull` first if
  the tuning panel has no Frame buffer group).
- [ ] In the tuning panel, under **Curl rules**: `CURL_SWING: upper_arm_trunk_drift` to `48`
  and `CURL_PARTIAL_ROM: elbow_min` to `106`. On the pilot takes the packaged limits cued a
  swing on clean curls (19 of 54) and missed 4 of 17 partial ones; these two values would
  have been quiet on all 92 clean curls and caught all 17 partial ones. They are chosen on
  your own takes: demo settings, not results. **Reset** in the tuning panel undoes them.
- [ ] The script's "stand still, then take one step" must show no counts with the buffer on.
  Part 6b's check of this was not run, so check it here, before recording.
- [ ] Do one warm-up curl after starting the Bench or pressing **Reset counters**: the counter
  learns your range of motion on the first rep after a reset.

**First choose the fault.** The demo needs one fault whose cue appears on the faulty reps and
stays quiet on clean reps.

- [ ] Exercise **curl**, no recording. Do 5 clean curls: note any cue that appears.
- [ ] Do 3 curls that stop when the forearm is horizontal (partial range). Note the cue.
- [ ] Do 3 curls with a clear swing of the upper arm. Note the cue.
- [ ] Pick the fault that gave its cue every time and was quiet on the clean curls. Write it
  in the sheet. If neither works, write that down: it changes the demo script.
- [ ] Press **Reset counters**.

**Then record.**

- [ ] Click the coach page window and press **Win + Alt + R** (Xbox Game Bar records the
  window in focus, with sound, and shows a small timer). If Game Bar is disabled, use the
  Snipping Tool's video mode (Win + Shift + R) and draw the rectangle around the coach page.
- [ ] Walk to your mark and run the script:

  | Time | Do | The coach page shows |
  |---|---|---|
  | 0:00 | hold up the wrist with the kit | already connected |
  | 0:20 | stand still, then take one step | gate closed, no counts |
  | 0:40 | five clean curls | gate opens, count 1 to 5 |
  | 1:30 | two or three reps with the chosen fault | the cue for that fault |
  | 2:10 | put the weights down, stand still | the gate closes after about 6 s |
  | 2:30 | done | |

- [ ] Press **Win + Alt + R** again to stop. The file is in `Videos\Captures` as an `.mp4`.
- [ ] Watch it once. If the gate, the counts or the cue did not show, do it again.
- [ ] Delete the Part 6b screen recording from `Videos\Captures` once the sheet is filled in,
  so it is not mistaken for the demo video.
- [ ] Optional second angle: a phone on a shelf filming you from the side with the laptop
  screen in view, so the audience sees the wrist unit and the screen together.

Afterwards (any time before the presentation):

- [ ] Trim it to the 2:30 with the Windows Photos or Clipchamp trimmer. Keep the original.
- [ ] **Do not put it in the repository** (`*.mp4` is gitignored, and no video of a teammate
  is pushed anywhere). Keep it on the presentation laptop and on a USB stick. You are the
  person in it, so showing it in class is your decision.
- [ ] The slides are submitted as a PDF, which cannot play video: the demo slide carries the
  coach page screenshot, and the file is played from the desktop.
- [ ] Check that it plays on the presentation laptop with the projector attached, with
  sound, without a network connection.

## Part 8. Pose cost (no kit needed)

- [ ] Stop the Bench: Ctrl+C in its terminal. The camera light goes off and nothing is left
  running. (Only one program can hold the camera.)
- [ ] Laptop plugged in, browser closed. Stand on your mark and run:

  ```powershell
  uv run formcoach eval pose-cost --camera 0
  ```

  It reads the camera for 20 s without pose estimation, then 20 s with it. Stay in frame
  and do a few slow curls. Nothing is recorded.
- [ ] It writes `reports\pose_cost.md`. If it says a person was found in fewer than 90 % of
  the frames, run it again.

## Part 9. Shut down, copy, run the tables

- [ ] Switch the kit off. Do not leave it charging unattended.
- [ ] In the WSL clone (it has the training extra, which the `cnn` gate needs), copy the takes
  and the pose-cost report across. `data/team/` is gitignored and stays out of git.
  Adjust the Windows path:

  ```bash
  git switch main && git pull
  cp -r /mnt/c/Users/<you>/<path-to-clone>/data/team/S1 data/team/
  cp /mnt/c/Users/<you>/<path-to-clone>/reports/pose_cost.md reports/
  ```

- [ ] Either tell Claude "the takes are in `data/team/S1`" and stop here, or run it yourself:

  ```bash
  make eval-pilot
  ```

  It writes `reports/gating_pilot.md` (read the last table, "All sessions together"),
  `reports/latency.md` and `reports/transfer.md`.
- [ ] Give Claude the sheet below. From it and the reports Claude fills the paper's open
  measurements, updates `docs/devices.md`, and commits the four reports on a
  `data/pilot-results` branch (reports only, never `data/team/`).
- [ ] Give the slides session: the photos and the screenshot, the chosen demo fault, and the
  "All sessions together" table once it exists.

## The sheet (fill in as you go, then paste it to Claude)

```
Kit label and MAC:
Firmware before / after flashing:
Laptop clock resolution (Part 1):
Camera distance (m) / lens height (m):
Bench: device health rate (Hz) / drops:
Trial take: clock.method / clock.residual_ms / summary.latency_ms_median:
  session check (no problems, or its lines):
  if a rep was missing, reps in the three rows (always_on / recorded / recorded + 4 s):
Block takes kept:   curl [ ]  press [ ]  raise [ ]  squat [ ]
  counts on screen vs true reps, anything odd:
Fault sets kept:    curl [ ]  press [ ]  raise [ ]  squat [ ]
  cue shown for each:
Idle take kept [ ]   did the gate open during it? when?
Frame buffer check (Part 6b), counts L/R at the end of each:
  A, buffer off (15 expected at best):
  B, buffer 4 s (15 expected):
  C, pick up + 5 curls + step + put down (5 expected):
  lowest fps after the gate opened (B) / picture froze or jumped?:
  seconds until the counts were right (B):
  python.exe memory, buffer on, gate closed:
  decision for the demo (--preroll 4 / --preroll 2 / off):
Demo fault chosen:
  cue on the faulty reps? quiet on the clean reps?
Video recorded [ ]   plays offline with sound [ ]
Pose cost run [ ]    person found (%):
Anything that did not behave as written:
```

## If something goes wrong

| Symptom | What to do |
|---|---|
| Session check: `left arm reps 9 != expected 10`, and the same for the right arm | the gate opened a moment into the first rep; the take is good (Part 3 has a command that confirms it from the take) |
| The kept take is not in the folder you are looking at | hover over the path on the page for the whole path. It is under `data\team\` of the clone the Bench runs from, on this laptop; that folder is gitignored and is not in any other clone |
| PowerShell: `failed to remove file ...\.venv\lib64: Access is denied` | `uv` was run in this folder from WSL and left a Linux environment. In a WSL shell: `rm -rf /mnt/c/Users/<you>/<path-to-clone>/.venv`. Then in PowerShell run the `uv sync …` line of Part 1 again (the pose model in `models/` is kept) |
| WSL: `formcoach bench needs the bench extra` in the Windows folder | the same cause: do not run the Bench from WSL (no camera, no Bluetooth). Fix as in the row above and use PowerShell |
| `cannot serve on 127.0.0.1:8010` | another Bench is running: stop it, or add `--http-port 8011` |
| **True reps** was left empty, or typed wrong, when a take was kept | no need to record it again. In PowerShell, in the clone: `uv run formcoach session set-reps data\team\S1\<id> 10` (reps per arm). A fault set kept with **Form** on `clean`: `uv run formcoach session set-form data\team\S1\<id> partial` (or `no_lockout`, `bent_elbow`, `shallow`). `type data\team\S1\sets.csv` shows which take is which |
| The tuning panel has no **Frame buffer** group, or `bench --help` has no `--preroll` | the clone is older than the frame buffer. Stop the Bench (Ctrl+C), `git pull`, start it again, and reload the pages with Ctrl+F5. Takes already kept are not touched |
| The console reads about 15 fps instead of 30 | plug the laptop in (the squat block take, recorded on battery, ran at 16 frames/s) and check the light; a webcam halves its frame rate in dim light |
| No camera, or a black one | try `--camera 1`; check Windows camera permissions; close Teams and Zoom |
| Kit not in the scan list | one Bluetooth client per kit: close the BLE viewer and any other `formcoach`; switch the kit off and on |
| Two identical names listed | a kit on old firmware: Identify, then label it, or flash it (Part 1) |
| "disconnected, retrying" on a page | the Bench process stopped; the page reconnects when it is back |
| The Bench window is gone | it stops when its terminal closes; takes already kept are on disk |
| Coach page shows no cue delay in the summary | the coach page was hidden or minimised; keep it visible |
| "device clock restarted" at Keep | the kit rebooted mid-take (battery or switch); keep the take, charge, redo it |
| Counts stop for one arm | that arm left the frame or was hidden by the body; step back, face the camera |
| Upload to the kit fails | hold BOOT, tap RESET, release BOOT, upload again; try another cable (some carry no data) |

Anything else: paste the terminal output and the link log into the session with Claude.

## What is left for the presentation after this

- [ ] Slides: the pending cells in `docs/slides/outline.md` are filled from
  `reports/gating_heldout.md`, `reports/rules_heldout.md` and the pilot tables. The slide
  PDF is due **Monday Dec 7**.
- [ ] The team rehearses the full 15 minutes twice with a timer, including the switch from
  the slides to the browser.
- [ ] The night before: charge the kit, attended. Pack a second kit and a USB-C cable.
- [ ] In class, before the talk begins, start the Bench and connect the kit, and leave the
  coach page open:

  ```powershell
  uv run formcoach bench --camera 0 --exercise curl --video-width 1280
  ```

  The Bench starts with the 2 s frame buffer (ADR-0047): check that **Frame buffer →
  Length** shows `2.0 s`, then set the two curl limits of Part 7 again (they are not saved
  between runs unless you used **Save as rules file…** and start with `--rules FILE`).

- [ ] Check the room: the camera sees the lifter's whole body, front on, with space to step back.
- [ ] If the kit does not connect within 20 seconds during the demo, play the video and
  narrate over it. After that: `uv run formcoach bench --fake` (no hardware at all), then
  `uv run formcoach demo --source replay --headless`.
