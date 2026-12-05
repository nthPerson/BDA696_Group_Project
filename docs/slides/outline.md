# Final presentation: plan, slide outline and content

**Talk:** Wednesday 2026-12-09, 15 minutes, questions after. **Slide PDF due on Canvas:** Monday
2026-12-07 (Robert submits). **Final report due:** 2026-12-11.

This file is the plan for the talk. It holds what goes on each slide, what to say, and where each
number comes from. The slide deck itself is not built yet; Robert gives the signal for that. Until
then, change the plan here.

## 1. What was decided (Robert, 2026-12-02 and 12-04)

| Topic | Decision |
|---|---|
| Story | **The working system.** We built a wearable and a pipeline that run end to end; the talk explains how it was built and how well each part performs. |
| Order | The assignment's order (overview, data, processing, architecture, comparison, results, conclusions). The system diagram comes back on each section with the current part highlighted. |
| Time | **12 minutes of slides, then a 3-minute live demo**, all inside the 15-minute limit. The demo has a hard stop. |
| Demo | Live, on the **Bench coach page**, **after the conclusions**. The audience will want to keep going, so everything graded is finished before it starts. |
| Speakers | **No names on sections yet.** The talk is cut into five speaking slots (§3). Two are technical; three use plain language and come with full talking points. Everyone speaks. |
| Results | Built from what is in `reports/`. Four items are still being worked on (§2) and are marked **PENDING** where they appear. |
| Honest numbers | Results that did not go our way stay in and are stated plainly (slides 9 to 12). The assignment grades interpretation and tradeoffs. *(Claude's proposal; Robert has not objected.)* |
| Hardware depth | The wearable gets part of slide 6 and the demo, not its own section. The assignment does not grade hardware directly. *(Claude's call.)* |

## 2. Pending work that changes slides

Robert is finishing these in another session. Each has a tag used in the slide notes below. When
one lands, replace the tagged text with the new number and its `reports/` file. If one does not
land by Dec 7, use the fallback wording.

| Tag | Work | Slides | Fallback if it does not land |
|---|---|---|---|
| **PENDING-GATING** | Gated vs always-on on full MM-Fit workouts with the CNN gate | 10, 11 | Present the one 30-second session as a first test and say the full benchmark is not finished. |
| **PENDING-RULES** | Held-out evaluation of rules with calibrated thresholds | 9, 11, 12 | Present the anatomical-threshold result (1 of 11 rules valid) and say calibration is in progress. |
| **PENDING-TEAM** | Team recordings with our own wearable, and model transfer to it | 9, 12 | Keep it as a limitation: no public sensor is ours, and transfer to ours is not measured. |
| **PENDING-BENCH** | Bench verified with a real kit and webcam | 3, 6, 13 | No fallback. The demo is Bench only, so this must work before Dec 7. See §6. |

## 3. Speaking slots

Slots are ordered as they happen. The team assigns people; the only constraint is that slots 3 and
4 go to the two people who can take technical questions.

| Slot | Slides | Time | Level | What the speaker does |
|---|---|---|---|---|
| 1 | 1 to 3 | 1:45 | Plain | Introduces the team, the problem and the idea. |
| 2 | 4 to 5 | 2:30 | Plain, with numbers | Presents the datasets and how they were prepared. |
| 3 | 6 to 7 | 2:45 | **Technical** | Explains the system and the three gate models. |
| 4 | 8 to 10 | 3:30 | **Technical** | Presents the results. |
| 5 | 11 to 12 | 1:30 | Plain | Gives conclusions, uses, limits and next steps. |
| Demo | 13 | 3:00 | Plain | Two people: one wears the kit and lifts, one narrates. |

The demo pair can be any two members; it is a good second part for people in slots 1, 2 or 5.

**Questions.** The assignment expects every member to be able to answer questions. Section 7 has a
one-page fact sheet for everyone and the likely questions with short answers. If a question goes
deeper than the fact sheet, it is fine to say "I'll hand that to [slot 3 or 4 speaker]".

## 4. How the slides cover the assignment

| Assignment component | Slides |
|---|---|
| 1. Project overview | 1, 2, 3 |
| 2. Data sources (including size and licenses) | 4 |
| 3. Data processing and preparation | 5 |
| 4. Model or AI-system architecture | 6, 7 |
| 5. Baseline, comparison and refinement | 7 |
| 6. Evaluation and results | 8, 9, 10 |
| 7. Conclusions, applications and limitations | 11, 12 |
| 8. Sources | short citations on 2, 4, 6, 7; full list on 14 |

## 5. Slide by slide

Each slide lists what is **on the slide**, the **visual**, the points to **say** (talking points,
not a script to read), and the **source** of every number. Slide text stays short; the detail is
spoken.

---

### Slide 1. Title (slot 1, 0:15)

**On the slide**
- FormCoach: a wrist sensor that tells the camera when to watch your form
- Robert Ashe, Christian Byars, Bryce Hall, Rochelle Reyes, Ruby Rios Ramirez
- BDA 696, San Diego State University, Fall 2026 · Professor Ryan Lafler

**Visual:** photo of the wearable on a wrist (to be taken; **PENDING-BENCH** session is a good time).

**Say:** one sentence. "We built a wrist wearable and a laptop app that give feedback on
weightlifting form, and we'll show it running at the end."

---

### Slide 2. The problem (slot 1, 0:45)

**On the slide**
- Lifting alone means no one checks your form
- A camera can check it, but watching every frame is costly and always recording
- A wrist sensor is cheap and always on, but cannot see posture

**Visual:** two columns, camera vs wrist sensor, each with one strength and one weakness.

**Say**
- Faults like a half-range curl or swinging the weight are easy for an observer to see and hard
  to feel yourself.
- Pose estimation is the most expensive step on a laptop without a graphics card, and a camera
  that is always on records far more than it needs.
- Wrist sensors already detect and count exercise cheaply (Morris et al., 2014). They cannot judge
  posture.
- Who it is for: people training at home, and potentially physical-therapy patients between visits.

**Source:** `docs/report/draft-short.md` §1.

---

### Slide 3. The idea and the objective (slot 1, 0:45)

**On the slide**
- Let the cheap sensor decide **when** the expensive model runs
- Four dumbbell exercises: curl, overhead press, lateral raise, squat
- Output: a rep count and one form cue per repetition
- Question we set out to test: *same feedback as an always-on camera, from a fraction of the frames?*

**Visual:** the system diagram in its simplest form, three boxes: wrist sensor → "exercise
started" → camera and form check → feedback. This is the diagram that returns on later slides.

**Say**
- The wearable runs a very small neural network that answers one question: is this person
  exercising right now?
- Only when the answer is yes does the laptop analyze the camera.
- We will show three things: the gate works on people it has never seen, it fits on a $16 device,
  and where the system does not yet do what we hoped.

**Source:** `docs/report/draft-short.md` §1 and §5.

---

### Slide 4. Data sources (slot 2, 1:15)

**On the slide**

| | RecoFit | MM-Fit | RecGym |
|---|---|---|---|
| People, hours | 94, 79.4 h | 10, 13.7 h | 10, 65.3 h |
| Sensor | forearm, 50 Hz | two smartwatches, 100 Hz | wrist, pocket, leg; 20 Hz |
| Labels | 75 activities | 616 sets with rep counts; 3-D pose | 12 workouts |
| Format, size | MATLAB, 3.1 GB | NumPy and CSV, 3.6 GB | CSV, 475 MB |
| License | CDLA-Permissive-2.0 | MIT | CC BY 4.0 |

- **114 people, 158 hours, about 29 million sensor samples, about 7 GB**
- Citations under the table: Morris et al. (2014); Strömbäck et al. (2020); Bian & Lukowicz (2025)

**Visual:** the table, with the totals line large.

**Say**
- All three are public datasets of people exercising while wearing motion sensors. Each sample is
  six numbers: acceleration and rotation on three axes.
- Why three: RecoFit has many people, which lets us test on people the model never saw. MM-Fit is
  the only one with body pose and rep counts for all four of our exercises. RecGym is a third
  group used as a cross-check.
- Size: after preparation this is 597,453 labelled examples with 63 features each, well past the
  course minimum of 25,000 by 15.
- Known problems: RecoFit's sensor is on the forearm, not the wrist. MM-Fit has only 10 people.
  RecGym's values are rescaled to 0 to 1, so we never mix it with the other two.
- One command per dataset downloads it, checks it against a checksum, and records the source and
  license. No raw data is in the repository.

**Source:** `reports/data_profile.md`; `docs/report/draft-short.md` Table 1; `data/MANIFEST.md`.

---

### Slide 5. Data processing (slot 2, 1:15)

**On the slide** (as a left-to-right flow)
1. 3 formats → one schema, standard units, one clock → **314 Parquet files**
2. 97 original labels → **6 classes** (curl, press, raise, squat, other exercise, idle)
3. Resample to 50 Hz → two-second windows, one per second
4. Keep windows where at least 80% of samples share a label → **597,453 windows**
5. Each window stored twice: raw 100 × 6 signal, and **63 features**

- Tools: NumPy, pandas, PyArrow, SciPy, DuckDB · process pool · about 3 GB of memory, 35 seconds

**Visual:** the flow, plus `reports/figures/data_profile_minutes.png` (minutes per class, log
scale) on the right.

**Say**
- The three datasets come in three formats with different units, rates and label names. Loaders
  convert them into one common layout so every later step treats them the same way.
- 50 Hz is the rate of our own wearable, so the models train on data that looks like what the
  device will produce.
- The 63 features are nine statistics, such as the dominant frequency, on each of the six sensor
  axes and on overall acceleration.
- What the chart shows: the data is very unbalanced. In RecoFit, idle time outweighs lateral raise
  by more than 100 to 1, and our four exercises are 6.5% of recorded time. That is why our results
  use macro-F1, a score that weights every class equally.
- One more finding that matters later: only 25% of MM-Fit recording time is inside an exercise
  set. So a perfect gate would let the camera skip about three quarters of the frames.
- Each recording is processed independently and in parallel. At about 7 GB that was enough; we did
  not need Dask or Spark, and we say so.

**Source:** `reports/data_profile.md`; `docs/report/draft-short.md` §3 and §4.

---

### Slide 6. System architecture (slot 3, 1:20)

**On the slide**
- The full diagram, `docs/report/figures/architecture.png`
- Wearable: Seeed XIAO ESP32-S3 + Bosch BMI160 motion sensor, about $16 in parts, five built
- Gate opens after 1 s of detected exercise, closes after 6 s of idle

**Visual:** the architecture figure, wearable row on top, laptop row below. A small photo of the
opened wearable beside it. A screenshot of the Bench coach page if **PENDING-BENCH** has landed.

**Say**
- Top row, on the wrist: the sensor is read 50 times a second. Every half second, a neural network
  classifies the last two seconds. The result and the raw samples go to the laptop over Bluetooth
  Low Energy.
- Bottom row, on the laptop: while the gate is open, the app takes webcam frames, runs MediaPipe
  pose estimation (Bazarevsky et al., 2020) to find 33 body landmarks, turns them into joint
  angles, finds each repetition, and checks it against rules.
- Why it is split this way: the gate has plenty of labelled data and a hard memory limit, which
  suits a tiny learned model. Form faults have no public labels for our exercises (Parmar et al.,
  2022), so form is judged by 16 written rules that can be read and tested.
- The whole laptop pipeline also runs on recorded sessions, so nothing in our analysis depended on
  the hardware working.

**Source:** `docs/report/draft-short.md` §5; `docs/02-system-design.md`; `docs/devices.md`.

---

### Slide 7. Three gate models, a baseline, and what we refined (slot 3, 1:25)

**On the slide**

| | Input | Size | Runs on the wearable? |
|---|---|---|---|
| **Baseline:** motion-energy threshold | variance of acceleration | one number | yes |
| **Random forest** (scikit-learn) | 63 features | 200 trees | no |
| **1-D CNN** (Keras) | raw 100 × 6 window | 6,390 parameters | after conversion |
| **CNN, 8-bit** (TensorFlow Lite Micro) | same | 16.8 KB | **yes** |

- Tested only on **people the model never saw**
- Refinements: adaptive rep thresholds · rule thresholds calibrated per pose source · quantization cost 0.5 points, so no retraining was needed

**Visual:** the table; the gate box of the system diagram highlighted in a corner.

**Say**
- The baseline is the gate that costs nothing: if the wrist is moving a lot, call it exercise. A
  model has to beat that to earn its place in the device's memory.
- The random forest uses the hand-built features. The CNN learns its own features from the raw
  signal, and it is the only one small enough to convert for the microcontroller (David et al.,
  2021; Jacob et al., 2018).
- Evaluation design: every score is from held-out people, in subject-grouped folds. Testing on
  people who are also in the training data would overstate how well the model works for a new user.
- Three things changed during development. The rep counter first used fixed angle limits and
  counted nothing on MM-Fit; limits that adapt to the recent range of motion fixed it. Rule
  thresholds written from anatomy failed, so they are now calibrated from real repetitions.
  Converting the CNN to 8-bit cost 0.5 points of macro-F1, under our 2-point limit, so we did not
  need quantization-aware training.
- Not done: hyperparameter tuning and ablations.

**Source:** `docs/report/draft-short.md` §5 and §6; `reports/gate_cnn_export.md`.

---

### Slide 8. Result 1: the gate works on new people and fits on the device (slot 4, 1:15)

**On the slide**

| Gate model (RecoFit, 94 people, 5 folds) | Accuracy | Macro-F1 | Exercise caught | False openings |
|---|---|---|---|---|
| Energy threshold (baseline) | 0.688 | 0.668 | 50% | 17% |
| Random forest | 0.872 | 0.867 | 79% | 7% |
| CNN | 0.840 | 0.837 | 80% | 13% |
| CNN, 8-bit (on the wearable) | 0.835 | 0.832 | 80% | 14% |

- On the device: **16.8 KB** model · **6.2 KB** working memory · **13.4 ms** per decision

**Visual:** bar chart of macro-F1 for the four models (build it from the report files when the
deck is made), with the table beside it. Optional: `reports/figures/loso_cnn-int8_active_recofit_confusion.png`.

**Say**
- Both learned models clearly beat the baseline, which catches only half of the exercise windows.
- The forest scores three points higher than the CNN. But look at the two kinds of error. They
  catch about the same share of exercise. The CNN's extra errors are false openings.
- For a gate those errors are not equal. A missed window can lose a repetition. A false opening
  only wastes some camera frames. On the error that matters more, the model that fits on the
  device is level with the forest.
- 13.4 ms is under 3% of the half second between decisions, and the model uses 6.2 KB of a 40 KB
  memory budget.

**Source:** `reports/loso_energy_active_recofit_5fold.md`, `reports/loso_rf_active_recofit_5fold.md`,
`reports/loso_cnn_active_recofit.md`, `reports/loso_cnn-int8_active_recofit.md` (the "caught" and
"false openings" columns are computed from the confusion matrices in those files); `reports/device.md`;
`reports/gate_cnn_export.md`.

---

### Slide 9. Result 2: what transfers, and what does not (slot 4, 1:15)

**On the slide**

| Random forest, exercise recognition | Macro-F1 |
|---|---|
| Train and test on MM-Fit (different people) | 0.950 |
| Train on RecoFit, test on MM-Fit | **0.333** |

| Rep counting, mean error per set (MM-Fit) | Curl | Press | Raise | Squat |
|---|---|---|---|---|
| Wrist-signal peak counting (baseline) | 0.69 | 3.66 | 1.87 | 3.71 |
| From pose | 0.22 | 0.97 | 0.04 | 0.03 |

- Form rules with textbook thresholds: **1 of 11** both passed correct reps and caught the fault
- **PENDING-RULES:** result with calibrated thresholds on held-out reps

**Visual:** the two small tables side by side; `reports/figures/rules_validation_metrics.png` if
there is room.

**Say**
- New people are fine. A new sensor position is not. Trained on RecoFit, where the sensor is on
  the forearm, and tested on MM-Fit, where it is on the wrist, recognition collapses. Our wearable
  is a third position, so we cannot assume public-data models work on it. That is why the device
  model trains on both datasets with rotation augmentation.
- Counting reps from pose is accurate for three of four exercises. Press loses about one rep per
  set.
- Rules: we tested 2,320 MM-Fit repetitions as correct form, then the same repetitions with
  artificial faults added. With thresholds written from anatomy, several rules fired on every
  single rep. The rule engine works; the thresholds do not carry over from one pose source to
  another. In MM-Fit's pose data the elbow only moves between about 94° and 133° in a curl, far
  less than a textbook says.
- **PENDING-RULES:** say what calibrated thresholds achieve on reps they were not calibrated on.
- **PENDING-TEAM:** if team recordings land, add one line on how the gate does on our own wearable.

**Source:** `reports/loso_rf_exercise_mmfit.md`, `reports/transfer_rf_exercise_recofit-to-mmfit.md`,
`reports/baseline_repcount.md`, `reports/rules_validation.md`.

---

### Slide 10. Result 3: gated vs always-on camera (slot 4, 1:00)

**On the slide** (current content; **PENDING-GATING** replaces it)

| Gate | Frames analyzed | Reps | Faults | Same feedback? |
|---|---|---|---|---|
| Always on (baseline) | 99.9% | 10 | 25 | reference |
| Energy threshold | 82.9% | 10 | 25 | yes |
| Random forest | 79.2% | 9 | 22 | no |

- One replayed 30-second MM-Fit session with ten curls
- Best possible on MM-Fit: about 25% of frames

**Visual:** the table, and a timeline strip showing the gate open and closed over a session with
the reps marked (build it from the benchmark output when the deck is made).

**Say**
- This is the direct test of our starting question, and it is the least finished part.
- Current evidence: on one short session, the energy gate reproduced every rep and every fault
  while skipping 17% of the frames. The model gate skipped more but lost one rep at a gate
  boundary, which changes the feedback.
- That session was cut tightly around one set, so it understates the saving. Across whole MM-Fit
  workouts only a quarter of the time is exercise.
- What it teaches: a gate should open quickly and stay open when in doubt.
- **PENDING-GATING:** replace the table with full MM-Fit workouts using the CNN gate: frames
  analyzed, reps and faults matched against always-on. State the result as it is, whichever way
  it goes.

**Source:** `reports/gating.md`; `docs/report/draft-short.md` §4 (the 25% figure).

---

### Slide 11. Conclusions (slot 5, 0:50)

**On the slide**

| We set out to show | Result |
|---|---|
| A gate that works on new people | **Yes.** Macro-F1 0.83 to 0.87, against 0.67 for the baseline |
| It fits on a $16 wearable | **Yes.** 16.8 KB, 13.4 ms per decision |
| Reps counted from pose | **Mostly.** Three of four exercises |
| Form rules that are valid | **Not yet** with textbook thresholds · **PENDING-RULES** |
| Same feedback from fewer frames | **Shown once, on a short session** · **PENDING-GATING** |

- A complete, open, reproducible system: data pipeline, three gate models, firmware, five wearables, live app

**Visual:** the table as a scorecard with a mark per row.

**Say**
- We built the whole thing: a pipeline over three public datasets, a gate in three versions, a
  pose and rules pipeline, firmware, and five working wearables.
- The learned gate is the strongest result. It generalizes to new people and the deployable
  version gives up very little.
- Two parts are not finished, and we know why. Rule thresholds have to be calibrated for each
  camera and pose model. And models do not survive a change of sensor position.
- Everything is in a public repository, and one command regenerates every table we showed.

**Source:** slides 8 to 10; `docs/report/draft-short.md` §8 and §9.

---

### Slide 12. Uses, limits and next steps (slot 5, 0:40)

**On the slide**
- **Uses:** home strength training · range-of-motion tracking between physical-therapy visits · any camera system that should run only when needed
- **Limits:** 10 people with pose data · no public sensor matches ours (**PENDING-TEAM**) · no real fault labels, so faults are simulated · four exercises, one front camera
- **Privacy:** the camera is analyzed less of the time · team video never leaves its owner's laptop
- **Next:** a learned fault classifier · personal calibration from a few reps · more exercises and camera angles

**Visual:** four short blocks; no figure.

**Say**
- The pattern is wider than fitness: a cheap always-on sensor that wakes an expensive model saves
  energy and limits recording.
- The main limits are data and labels. Nobody has published labelled form faults for these
  exercises, so our fault tests use artificial faults that may not look like real ones.
- FormCoach is a training aid, not a medical device, and its messages are cautious on purpose,
  because wrong feedback could teach a wrong movement.
- Close with the hand-off: "That is the system on paper. Here it is running."

**Source:** `docs/report/draft-short.md` §8 and §9.

---

### Slide 13. Live demo (two people, 3:00, hard stop)

**On the slide:** "Live demo" and the project name. The projector then switches to the Bench coach
page. Script and checklist are in §6.

---

### Slide 14. Sources (in the PDF; shown only if asked)

Full references in APA 7, the same list as the report: Bazarevsky et al. (2020); Bian & Lukowicz
(2025); David et al. (2021); Jacob et al. (2018); Morris et al. (2014); Parmar et al. (2022);
Pedregosa et al. (2011); Strömbäck et al. (2020). Copy the entries from
`docs/report/draft-short.md` §11. Add the repository link:
https://github.com/nthPerson/BDA696_Group_Project.

## 6. The live demo

Three minutes, on the Bench coach page (`docs/howto/bench.md`). One person wears the kit and lifts
(the lifter). One person talks (the narrator). A third person watches the clock and calls time at
2:45.

### Script

| Time | Lifter | Narrator says | Screen shows |
|---|---|---|---|
| 0:00 | Holds up the wrist | "This is the wearable: a $16 board, a motion sensor and a battery." | Coach page, already connected |
| 0:20 | Stands still, then walks a step | "Nothing is happening, so the gate is closed and the camera is not being analyzed." | Gate closed, no counts |
| 0:40 | Five clean curls | "The wrist model sees exercise, the gate opens within about a second, and each rep is counted from the camera." | Gate open, count 1 to 5 |
| 1:30 | Two or three reps with one deliberate fault | "Now a fault." Name it. | The cue for that fault |
| 2:10 | Puts the weights down | "Six seconds of idle and the gate closes again." | Gate closes |
| 2:30 | | "That is FormCoach. We're happy to take questions." | |
| 3:00 | | Hard stop, even mid-rep. Extra requests from the audience go to the question period. | |

**Which fault to show** is chosen at rehearsal: pick one rule that fires on the faulty rep and
stays quiet on the clean reps with the current webcam thresholds. A rule that fires on every rep
would undercut the demo. *(Claude's proposal.)*

### Before Dec 7 (PENDING-BENCH)

The Bench has been verified only with `--fake` and automated tests. The demo depends on these:

- [ ] Run `docs/howto/bench.md` §9 (hardware checklist) on the laptop that will be used in class.
      A real camera and Bluetooth need native Windows, macOS or Linux; WSL2 has neither.
- [ ] Coach page shows the gate, the count and a cue with a real kit and webcam.
- [ ] Pick the demo exercise (curl is the plan) and the one fault to show.
- [ ] Take the screenshots and the wearable photo for slides 1 and 6.
- [ ] Record one clean run of the coach page as a backup clip. *(Claude's proposal: Robert chose
      "Bench only" with no fallback; a recording costs nothing once the Bench works.)*
- [ ] Rehearse the full 15 minutes twice with a timer, including the switch from slides to the
      browser.

### On the day

- [ ] Kit charged the night before, following the battery rules below. Bring a second kit and a
      USB-C cable.
- [ ] Start the Bench and connect the kit **before** the talk begins: `make bench ARGS="--camera 0 --exercise curl --video-width 1280"`. Leave the coach page open in a browser tab.
- [ ] Check the room: the camera must see the lifter's whole body, front on, with space to step
      back.
- [ ] Dumbbells or a stand-in of similar size.
- [ ] If the kit will not connect within 20 seconds during the demo, play the backup clip and
      narrate over it.

### Battery safety

- Protected cells only; verify polarity with a meter before soldering.
- Charge only through the XIAO's USB-C with the slide switch ON, while attended, on a non-flammable surface. Never charge a swollen, punctured or hot cell.
- Insulate the cell from the XIAO's underside pads (Kapton/foam tape); no screws or sharp edges touching the cell inside the case.
- If a cell is damaged, put it in a metal container away from flammables and dispose of it at a battery drop-off; do not throw it away.

## 7. For every speaker

### Six facts everyone should be able to say

1. **What it is:** a wrist sensor decides when the camera analyzes your form, so the camera does
   not run all the time.
2. **The data:** three public datasets, 114 people, 158 hours, about 600,000 labelled two-second
   examples.
3. **The models:** a simple threshold as the baseline, a random forest, and a small neural network
   that also runs on the wearable.
4. **The main result:** on people it never saw, the learned gate scores 0.83 to 0.87 against 0.67
   for the baseline, and the on-device version decides in 13.4 ms.
5. **What did not work yet:** form-rule thresholds from textbooks, and models moved to a different
   sensor position.
6. **How we know:** every number comes from a script in the public repository, tested on people
   held out of training.

### Likely questions

| Question | Short answer | Who takes it further |
|---|---|---|
| Why not just run the camera all the time? | Pose estimation is the biggest cost on a laptop with no graphics card, and an always-on camera records more than needed. | Slot 3 |
| Why did the random forest beat the neural network? | It did, by three points. But it cannot run on the microcontroller, and the CNN's extra errors are the cheap kind: false openings, not missed exercise. | Slot 4 |
| Why rules and not a trained form classifier? | No public dataset labels form faults for these exercises. Rules can be read and tested without labels. | Slot 3 |
| How much camera time does it actually save? | **PENDING-GATING.** Today: 17% on one short clip; at most about 75% on MM-Fit workouts. | Slot 4 |
| Does it work on your own wearable? | It runs on it, as the demo shows. How accurate the public-data model is on our sensor is **PENDING-TEAM**. | Slot 4 |
| Is this big data? | About 7 GB raw, 29 million samples, 597,453 windows by 63 features. Processed in parallel, one file per recording. It did not need Dask or Spark, and we did not add them for show. | Slot 2 |
| What about privacy? | The camera is analyzed only during sets, video stays on the owner's laptop, and people are coded S1 to S5. | Slot 5 |
| What would you do with more time? | Record more people with our own sensor, calibrate the rules per camera, and try a learned fault classifier if labels become available. | Slot 5 |

## 8. Still to decide (team)

- Who takes each slot, and who are the lifter, narrator and timekeeper.
- Whether to record the backup clip (§6).
- Which fault the demo shows (at rehearsal).
- Deck tool: an editable `.pptx` under `docs/slides/` is the plan unless the team prefers Google
  Slides. *(Claude's assumption; not yet confirmed.)*
