# Final presentation: plan, slide outline and content

**Talk:** Wednesday 2026-12-09, 15 minutes, questions after. **Slide PDF due on Canvas:** Monday
2026-12-07 (Robert submits). **Final report due:** 2026-12-11.

This file is the plan of record for the talk. **The deck is built** (2026-12-06):

| File | What it is |
|---|---|
| `FormCoach_Final_Presentation.pptx` | The editable deck, 15 slides, with speaker notes on every slide |
| `FormCoach_Final_Presentation.pdf` | The slide PDF for Canvas |
| `speaker-notes.md` | The same notes as a page you can read without PowerPoint |
| `build_deck.js`, `prep_images.py` | The scripts that make the three files above (§9) |
| `pics/`, `assets/` | Photos and screenshots; the crops the slides use |

Slides 1 to 12 are presented (12 minutes). Slide 13 is the live demo (3 minutes). Slides 14
(sources) and 15 (backup: the pilot table) are in the PDF and are shown only if someone asks.

## 1. What was decided (Robert, 2026-12-02 and 12-04)

| Topic | Decision |
|---|---|
| Story | **The working system.** We built a wearable and a pipeline that run end to end; the talk explains how it was built and how well each part performs. |
| Order | The assignment's order (overview, data, processing, architecture, comparison, results, conclusions). A strip at the bottom of slides 4 to 10 shows which part of the system the slide is about. |
| Time | **12 minutes of slides, then a 3-minute live demo**, all inside the 15-minute limit. The demo has a hard stop. |
| Demo | Live, on the **Bench coach page**, **after the conclusions**. The audience will want to keep going, so everything graded is finished before it starts. |
| Speakers | **No names on sections yet.** The talk is cut into five speaking slots (§3). Two are technical; three use plain language and come with full talking points. Everyone speaks. |
| Honest numbers | Results that did not go our way stay in and are stated plainly (slides 9 to 12). The assignment grades interpretation and tradeoffs. |
| Hardware depth | The wearable gets part of slide 6 and the demo, not its own section. *(Claude's call.)* |

Decided after the first build (Robert, 2026-12-06):

| Topic | Decision |
|---|---|
| Frame buffer | **Only the 2 s frame buffer is presented.** It is what the live app runs. The 4 s buffer was tested, makes the live video lag and gains little; it appears on no slide (one line in the notes of slide 10, in case someone asks). |
| Pilot | Used with confidence: the system works in practice. No PRELIMINARY label. Each slide that shows a pilot number carries one small line: a pilot with one person, a developer. Speakers say it once, plainly, and move on. |
| Conclusion | Slide 11 leads with what was achieved: an affordable form coach can be built from cheap hardware. "Not a product yet" and what comes next follow, quietly. The results that went against us stay on slides 9, 10 and 12. |
| Models | Slides 7 and 8 give each gate model a job: baseline, comparison, deployed on the wearable. |
| Activity recognition | Said plainly: the wrist CNN decides exercise or not (the gate). The exercise itself is chosen in the app. Recognizing it automatically was an offline test and is a next step. The random forest is not in the running system. |
| Form rules | Not the main contribution: a first set, written without an expert, enough to give useful cues. Both caveats stay. |
| Cost | The wearable is **about $35 in parts**, including band, printed case and hardware (Robert's estimate from the prices paid). |

## 2. Where the numbers come from

Every number on a slide comes from a file under `reports/`, named in that slide's notes. The
build script checks the quoted rows against those files and stops if a report has changed.

Three of the four items that were pending on 2026-12-04 have landed and are on the slides:

| Was pending | Now | Slides |
|---|---|---|
| Gated vs always-on on whole workouts | `reports/gating_heldout.md`, held-out subjects | 10, 11 |
| Rules with calibrated thresholds, held out | `reports/rules_heldout.md` | 9, 11, 12 |
| Bench on a real kit and webcam | Done 2026-12-05 (kit K5, firmware 1.1.2, Windows laptop) | 1, 3, 6, 13 |

### PENDING-PILOT: numbers that still come from STATUS, not from a report

There are no team recordings. There is a **pilot with one person, who is also a developer**
(Robert, kit K5, one evening). On the slides this is one small line under each pilot number; a
speaker says it once and moves on.

The pilot numbers on the slides come from `docs/STATUS.md` (entries of 2026-12-05): replays of
the takes with the wearable's recorded gate and the 2 s frame buffer, with the sets marked by
hand. The script-made tables (`reports/gating_pilot.md`, `reports/latency.md`,
`reports/transfer.md`) do not exist yet. The build prints a reminder when they do. Then check
the numbers in these places, all in `build_deck.js`:

| Slide | What quotes the pilot |
|---|---|
| 9 | The dark band: 180 of 180 reps counted (curl, press, raise; both arms) |
| 10 | The last card: 180 of 180 on 71 to 73% of the frames; 10 counts between sets against 26 |
| 11 | The fourth card: 180 of 180 |
| 12 | Two limits (one-person pilot; squat with the dumbbells at the chest) and the notes |
| 15 (backup) | Both tables: the block takes, and link, cue delay, idle take, second squat take, fault sets |

Not available at all: how accurate the public-data models are on our own sensor, as a number.

Two numbers are neither pilot nor report: the cost of pose estimation on the demo laptop is a
report (`reports/pose_cost.md`, slide 2), and the $35 cost of a wearable is Robert's estimate
(slides 6 and 11, the demo script).

## 3. Speaking slots

Slots are ordered as they happen. The team assigns people; the only constraint is that slots 3 and
4 go to the two people who can take technical questions. The deck's notes carry a placeholder for
each name.

| Slot | Slides | Time | Level | What the speaker does |
|---|---|---|---|---|
| 1 | 1 to 3 | 1:45 | Plain | Introduces the team, the problem and the idea. |
| 2 | 4 to 5 | 2:30 | Plain, with numbers | Presents the datasets and how they were prepared. |
| 3 | 6 to 7 | 2:45 | **Technical** | Explains the system and the three gate models. |
| 4 | 8 to 10 | 3:30 | **Technical** | Presents the results. |
| 5 | 11 to 12 | 1:30 | Plain | Gives conclusions, uses, limits and next steps. |
| Demo | 13 | 3:00 | Plain | Two people: one wears the kit and lifts, one narrates. A third keeps time. |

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

The exact slide text is in the deck. The talking points and the source of every number are in
`speaker-notes.md` (the same text as the deck's notes). This table is the map.

| # | Slot, time | Title | What is on it |
|---|---|---|---|
| 1 | 1, 0:15 | FormCoach | Subtitle, the five names, course line; photo of the wearable on a wrist |
| 2 | 1, 0:45 | Lifting alone, nobody checks your form | Camera vs wrist sensor, one strength and one weakness each; the measured cost of pose on every frame (65.3% of one core against 25.7%) |
| 3 | 1, 0:45 | A cheap sensor decides when the costly model runs | The four exercises, the output, the question we set out to test; three steps with the wearable photo and the coach page |
| 4 | 2, 1:15 | Three public datasets: 114 people, 158 hours | Totals, the dataset table (people, sensor, labels, format, license), 597,453 windows × 63 features against the course minimum, known problems |
| 5 | 2, 1:15 | Three formats become 597,453 labelled windows | The five processing steps; the minutes-per-class chart; imbalance, the 25% in-set time, tools |
| 6 | 3, 1:20 | How it works: the wrist decides, the laptop looks | The two rows of the system (wrist, laptop) with the opened wearable and the coach page. Three facts under them: where the activity recognition is (the wrist CNN: exercise or not; the exercise is chosen in the app), the random forest is not in this pipeline, about $35 in parts |
| 7 | 3, 1:25 | Three gate models, each chosen for a reason | Three cards: BASELINE (energy threshold), COMPARISON (random forest, laptop only), DEPLOYED ON THE WEARABLE (1-D CNN, converted to 8-bit); "every score comes from people the model never saw"; three refinements; what was not done |
| 8 | 4, 1:15 | The gate works on new people and fits on the device | Macro-F1 chart and table with the same three jobs (0.668, 0.867, 0.837, 0.832; the CNN shown as trained and on the wearable); why not deploy the forest; exercise caught and false openings; 16.8 KB, 6.2 KB, 13.4 ms |
| 9 | 4, 1:15 | What transfers, and what works on our own wearable | Recognizing which exercise, offline: 0.950 against 0.333 across sensor positions. Rep counting from pose against wrist peaks. Form rules, a first set: 1, then 6 of 11 calibrated on other people (7 in-sample), with both caveats. Band: 180 of 180 reps counted on our own wearable |
| 10 | 4, 1:00 | Gated: 97.3% of the reps on 59.3% of the frames | Always-on; held-out CNN gate without the buffer (54.6% of frames, 93.6% of reps); with the 2 s frame buffer (59.3%, 97.3%, same feedback 97.9%). Two bar charts of the same numbers. One pilot line |
| 11 | 5, 0:50 | An affordable form coach can be built: we built one | Four proofs (0.83 vs 0.67; 13.4 ms on a $35 wearable; 97.3% of reps on 59.3% of frames; 180 of 180 in the pilot), then "not a product yet" and what comes next |
| 12 | 5, 0:40 | Uses, limits and next steps | Seven limits; uses; privacy and safety; next |
| 13 | demo, 3:00 | Live demo | The coach page screenshot and the four things the audience will see |
| 14 | not presented | Sources | Eight references in APA 7 and the repository link |
| 15 | not presented | Backup: pilot on our own wearable | The pilot tables with the 2 s frame buffer (§2) |

Three things speakers keep exact:

- **The gating result is the 2 s one.** Gate alone: 54.6% of the frames, 6.4% of the reps lost.
  With the 2 s frame buffer: 97.3% of the reps kept, the same feedback on 97.9%, on 59.3% of the
  frames. The room to improve is on the slide too: the count error per set is 0.57 against 0.42
  for always-on, and an ideal gate would need about 31% of the frames.
- **Rules:** 6 of 11 work when calibrated on other people. MM-Fit has no form labels (its reps are
  taken as correct) and the faults are synthetic.
- **Never quote the `cnn_deployed` row** of the gating report as a result: that model was trained
  on most of the test people. The headline rows are the ones marked "held out".

## 6. The live demo

Three minutes, on the Bench coach page (`docs/howto/bench.md`, `docs/pilot-day.md` Part 7). One
person wears the kit and lifts (the lifter). One person talks (the narrator). A third person
watches the clock and calls time at 2:45.

The demo is **curl**. The planned fault is **partial range** (stop when the forearm is
horizontal), done **slowly**. The final choice is made at the rehearsal on 2026-12-06.

### Script

| Time | Lifter | Narrator says | Screen shows |
|---|---|---|---|
| before the talk | One warm-up curl after the Bench starts | | The counter learns the range of motion on the first rep after a reset |
| 0:00 | Holds up the wrist | "This is the wearable: a small board, a motion sensor and a battery, about $35 in parts." | Coach page, already connected |
| 0:20 | Stands still, then takes one step | "Nothing is happening, so the gate is closed and the camera is not being analyzed." | Gate closed, no counts |
| 0:40 | Five clean curls | "The wrist model sees exercise, the gate opens within about a second, and each rep is counted from the camera." | Gate open, count 1 to 5 |
| 1:30 | Two or three reps with the fault, slowly | "Now a fault." Name it. | The cue for that fault |
| 2:10 | Puts the weights down | "Six seconds of idle and the gate closes again." | Gate closes |
| 2:30 | | "That is FormCoach. We're happy to take questions." | |
| 3:00 | | Hard stop, even mid-rep. Extra requests from the audience go to the question period. | |

Do not press **Reset counters** after the warm-up curl: a reset makes the counter learn again.
If someone does press it, do another warm-up curl.

### Before Dec 9

- [x] Bench run on hardware (Robert, 2026-12-05).
- [x] Photos and screenshots for slides 1, 3, 6 and 13 (`pics/`).
- [ ] Rehearsal, 2026-12-06 (`docs/pilot-day.md` Part 7): choose the fault, check that standing
      still and taking one step shows no counts with the frame buffer on.
- [ ] **Backup video: not confirmed to exist yet.** It is recorded at the rehearsal. Until Robert
      confirms it, "play the backup video" below is a plan, not a fact. The video is never put in
      the repository.
- [ ] The coach page screenshot on slides 3, 6 and 13 was taken without a watch connected: its
      status bar reads **NO WATCH**, and slide 13 says so in its caption. Retake it with the kit
      linked if there is time (Robert decides; §8).
- [ ] The team rehearses the full 15 minutes twice with a timer, including the switch from the
      slides to the browser.

### On the day

- [ ] Kit charged the night before, following the battery rules below. Bring a second kit and a
      USB-C cable.
- [ ] Laptop plugged in. Start the Bench and connect the kit **before** the talk begins:

      ```powershell
      uv run formcoach bench --camera 0 --exercise curl --video-width 1280
      ```

      It starts with the 2 s frame buffer (ADR-0047) and needs no extra flag. Check that
      **Frame buffer → Length** reads `2.0 s`.
- [ ] Set the two curl limits of `docs/pilot-day.md` Part 7 in the tuning panel. They are not
      saved between runs. **They are demo settings, chosen on Robert's own takes. They are not
      results and appear on no results slide.**
- [ ] One warm-up curl. Leave the coach page open in a browser tab.
- [ ] Check the room: the camera must see the lifter's whole body, front on, with space to step
      back.
- [ ] Dumbbells or a stand-in of similar size.
- [ ] If the kit will not connect within 20 seconds during the demo, play the backup video and
      narrate over it with the same script (see above: not confirmed yet).

### Battery safety

- Protected cells only; verify polarity with a meter before soldering.
- Charge only through the XIAO's USB-C with the slide switch ON, while attended, on a non-flammable surface. Never charge a swollen, punctured or hot cell.
- Insulate the cell from the XIAO's underside pads (Kapton/foam tape); no screws or sharp edges touching the cell inside the case.
- If a cell is damaged, put it in a metal container away from flammables and dispose of it at a battery drop-off; do not throw it away.

## 7. For every speaker

### Six facts everyone should be able to say

1. **What it is:** a wrist sensor decides when the camera analyzes your form, so the camera does
   not run all the time. It costs about $35 in parts.
2. **The data:** three public datasets, 114 people, 158 hours, about 600,000 labelled two-second
   examples.
3. **The models:** a simple threshold as the baseline, a random forest as a strong comparison, and
   a small neural network that is the one running on the wearable.
4. **The main results:** on people it never saw, the gate on the wearable scores 0.83 against 0.67
   for the baseline, and decides in 13.4 ms. On whole workouts, the gated system with a 2-second
   frame buffer keeps 97.3% of the reps on 59.3% of the frames.
5. **It works on our own wearable:** in our pilot every rep of curl, press and raise was counted,
   180 of 180. That is one person so far, who is also a developer.
6. **How we know, and what is next:** every number comes from a script in the public repository,
   tested on people held out of training. Next: more people, squats, and rules reviewed by an
   expert.

### Likely questions

| Question | Short answer | Who takes it further |
|---|---|---|
| Why not just run the camera all the time? | Pose estimation is the biggest cost: on our demo laptop it takes 65.3% of one processor core, against 25.7% for the camera alone. An always-on camera also records more than needed, and it counts movement between sets as reps. | Slot 3 |
| Why did the random forest beat the neural network? | It did, by three points. But it cannot run on the microcontroller, and the CNN's extra errors are the cheap kind: false openings, not missed exercise. | Slot 4 |
| Why rules and not a trained form classifier? | No public dataset labels form faults for these exercises. Rules can be read and tested without labels. | Slot 3 |
| How much camera time does it save? | On whole MM-Fit workouts with people the gate never saw: it analyzes 59.3% of the frames and keeps 97.3% of the reps, with the same feedback on 97.9% of them. Without the frame buffer it analyzes 54.6% but loses 6.4% of the reps. An ideal gate would need about 31%, so there is room to improve. | Slot 4 |
| Is the feedback really the same? | Close, not identical: 97.3% of the reps are kept and 97.9% of those get the same feedback. Against the labelled counts the error is 0.57 reps per set, against 0.42 for always-on, and the gate makes fewer than half as many counts between sets (200 against 430). | Slot 4 |
| Why a 2-second buffer and not longer? | We also tested 4 seconds. It kept slightly more reps on more frames, but it makes the live video lag. The app runs 2 seconds, so those are the results we show. | Slot 4 |
| How does it know which exercise I am doing? | You choose it in the app. The wearable recognizes one thing, exercise or not. Recognizing the exercise automatically worked offline for new people (0.950) but not across sensor positions (0.333), so it is a next step, with data from our own sensor. | Slot 3 |
| Where is the random forest used? | Not in the running system. It is a strong comparison model on the laptop, and the model of the offline exercise-recognition test. | Slot 3 |
| Does it work on your own wearable? | Yes. In our pilot every rep of curl, press and raise was counted with the gate, 180 of 180, on 71 to 73% of the frames, with 10 counts between sets against 26 for always-on. That is one person so far, who is also a developer; testing with more people is next. Slide 15 has the table. | Slot 4 |
| What about squats? | That is a limit of a wrist sensor. In the pilot, with the dumbbells held at the chest the wrist hardly moved and the gate stayed closed: 1 of 10 squats counted in that set. With the dumbbells at the sides it worked: 9 and 11 counted for 10 and 10. | Slot 4 |
| How fast is the feedback? | In the pilot the cue appeared a median of 47 ms after the rep ended, at most 63 ms, over 148 cues. | Slot 4 |
| Do the form rules work on a webcam? | They are a first set, written without an expert. In the pilot every rule fired on its deliberate fault, but the press and raise rules also cue on clean reps, because only the curl rules have webcam thresholds, and those are provisional. That is not a measure of rule accuracy. | Slot 3 |
| What does the wearable cost? | About $35 in parts, including the band, the printed case and the hardware. | Slot 3 |
| Is this big data? | About 7 GB raw, 29 million samples, 597,453 windows by 63 features. Processed in parallel, one file per recording. It did not need Dask or Spark, and we did not add them for show. | Slot 2 |
| What about privacy? | The camera is analyzed only during sets, video stays on the owner's laptop, and people are coded S1 to S5. | Slot 5 |
| What would you do with more time? | Record more people with our own sensor, calibrate the rules per camera, and try a learned fault classifier if labels become available. | Slot 5 |

## 8. Still to decide

Team:

- Who takes each slot, and who are the lifter, narrator and timekeeper. The deck's notes have a
  placeholder for each.

Robert:

- **The pictures.** Two screenshots show Robert's face and room, in a public repository and in the
  PDF. The coach page screenshot reads NO WATCH (§6).
- **The backup video:** confirm that it exists after the rehearsal.
- **The demo fault:** partial range is the plan; confirm at the rehearsal.
- **Slide 15:** it is a backup slide. Promote it into the talk only by cutting time elsewhere.
- **The report and the deck now differ on the frame buffer.** `docs/report/draft.md` section 7.5
  headlines the 4 s setting (98.8% of the reps on 63.5% of the frames); the deck shows the 2 s
  setting (97.3% on 59.3%). Both are rows of `reports/gating_heldout.md`. Decide whether the
  report follows the deck.
- **The cost.** The deck says about $35 in parts. The per-unit prices in `docs/03-hardware.md`
  section 1 add up to about $20; the report or that table may need the same figure.

## 9. Rebuilding the deck

The deck is generated, so that every number can be traced and changed in one place.

```bash
npm install --prefix /some/scratch/dir pptxgenjs          # once, outside the repository
python docs/slides/prep_images.py                         # only if a picture changed (needs Pillow)
NODE_PATH=/some/scratch/dir/node_modules \
PLAYWRIGHT=/path/to/node_modules/playwright \
APPLY_THEME=/path/to/apply_theme.js \
  node docs/slides/build_deck.js
```

- Change slide text, numbers or notes in the `SLIDES` list of `build_deck.js`, then build again.
  The build fails if a quoted report row has changed, and warns about text that does not fit.
- **The PDF is not an export of the `.pptx`.** Both are drawn from the same slide list: the
  `.pptx` by pptxgenjs, the PDF by Chromium from an HTML copy of the slides. They carry the same
  text and layout; fonts and line breaks can differ slightly.
- **If someone edits the `.pptx` by hand in PowerPoint,** the next build overwrites it. After a
  hand edit, export the PDF from PowerPoint (File → Export → PDF) and do not run the build.
- The phone photos carry GPS location in their metadata. The originals stay in
  `pics/originals/`, which is not in git; `prep_images.py` writes the copies without metadata
  that are committed.
