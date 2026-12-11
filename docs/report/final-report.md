<!--
Team notes (not part of the submission; the build script leaves this comment out).

Final report, written 2026-12-10 from docs/report/draft-short.md (the submitted first draft),
docs/report/draft.md (the full working copy) and the presentation (docs/slides/).

- Build the Word and PDF files with docs/report/build_report.js (its header says how).
- Every number comes from a file under reports/, with three exceptions:
  (1) Section 7.6 and Table 6, the pilot: docs/STATUS.md, entries of 2026-12-05 (replays of the
      takes with the recorded gate and a 2 s frame buffer, sets marked by hand). The script-made
      pilot tables (reports/gating_pilot.md, latency.md, transfer.md) do not exist yet.
  (2) "about $35 in parts": Robert's estimate of 2026-12-06 from the prices paid.
  (3) "about 49% of one core" in Section 7.4: 25.7 + 0.593 x (65.3 - 25.7), the formula printed
      in reports/pose_cost.md, applied to the frames figure of Table 5.
- Frame buffer: 2 s is the headline (what the live app runs, ADR-0047); 4 s is one row of Table 5.
- Figures 4 and 5 are drawn by docs/report/figures/make_result_figures.py from reports/.
- Open: biographies of Ruby and Bryce (Section 10); each member checks their own bullet in
  Section 10; the coach-page screenshot in Figure 3 was taken without a watch connected.
-->

# FormCoach: Wrist-IMU-Gated Pose Estimation for Per-Repetition Exercise Form Feedback

*Final Report*

| | |
|---|---|
| **Authors** | Robert Ashe (group leader), rashe7414@sdsu.edu · Christian Byars, cbyars9785@sdsu.edu · Ruby Rios Ramirez, rriosramirez5574@sdsu.edu · Bryce Hall, bhall4430@sdsu.edu · Rochelle Reyes, rreyes2818@sdsu.edu |
| **Group name** | FormCoach |
| **Course** | BDA 696, Processing and Modeling Big Data, San Diego State University, Fall 2026 |
| **Instructor** | Professor Ryan Lafler |
| **Repository** | https://github.com/nthPerson/BDA696_Group_Project (public) |

## Abstract

People who lift weights alone get no feedback on their form. Camera-based pose estimation can
judge form, but running it on every frame is costly on an ordinary laptop. FormCoach uses a
low-cost wrist sensor to decide *when* the camera needs to look. A wearable built by the team
for about $35 in parts runs a small 8-bit neural network that detects "exercise in progress" and
signals a laptop over Bluetooth; only then does the laptop run pose estimation, count
repetitions, and apply rules that flag form faults on four dumbbell exercises. The models are
trained and evaluated on three public datasets (114 subjects), cut into 597,453 labelled
two-second windows. On people never seen in training, the network on the wearable detects exercise with macro-F1 0.83, against 0.67 for a
motion-energy threshold, and runs in 13.4 ms on the microcontroller. On 5.1 hours of whole
workouts by held-out subjects, the gated system with a two-second frame buffer kept 97.3% of the
repetitions that always-on vision counted, with the same feedback on 97.9% of them, while
processing 59.3% of the camera frames. Six of eleven form rules work on subjects held out of
their calibration. In a one-person pilot on our own wearable, every repetition of three exercises
was counted. The contribution is an open, reproducible reference design for sensor-gated form
feedback on inexpensive hardware.

**Keywords:** wearable inertial sensing; human activity recognition; pose estimation; TinyML;
sensor-gated computer vision; exercise form feedback

## 1. Introduction, Background and Objectives

Strength training at home is mostly unsupervised. Common form faults, such as a partial range of
motion or swinging the weight, are visible to an observer but not to the person lifting. A camera
with pose estimation can see them, but pose estimation on every frame is the dominant cost on a
laptop without a graphics card, and an always-on camera records far more than the task needs.
Wrist sensors have the opposite profile: they detect and count exercise cheaply (Morris et al.,
2014) but cannot judge posture. FormCoach uses the cheap sensor to decide when the expensive
model runs.

The building blocks exist. MediaPipe's pose model tracks body landmarks in real time on a CPU
(Bazarevsky et al., 2020), and TensorFlow Lite Micro runs small quantized networks on
microcontrollers (David et al., 2021; Jacob et al., 2018). Labelled form faults do not exist for
our exercises (Parmar et al., 2022), so we do not train a fault classifier.

The objective is to show that useful form feedback can be built from inexpensive consumer
hardware. The hypothesis is that *sensor-gated vision produces the same per-repetition feedback
as always-on vision while processing a fraction of the camera frames.* Our approach is to learn
only the gate, from public data, and to judge form with transparent rules on a pretrained pose
model. The pipeline also runs on recorded sessions, so no analysis depends on the hardware.

## 2. Data Sources and Acquisition

Three public datasets are used (Table 1). Together they hold about 29 million six-axis samples
from an inertial measurement unit (IMU), which measures acceleration and rotation. RecoFit
provides the many-subject cohort that makes unseen-subject evaluation meaningful. MM-Fit is the
only public set we found with wrist IMU, synchronized 3-D pose and repetition counts for all four
of our exercises.

**Table 1.** Public datasets and the task each one feeds (`reports/data_profile.md`).

| | RecoFit | MM-Fit | RecGym |
|---|---|---|---|
| Source | Morris et al. (2014) | Strömbäck et al. (2020) | Bian & Lukowicz (2025) |
| Subjects, duration | 94, 79.4 h | 10, 13.7 h | 10, 65.3 h |
| IMU | forearm, 50 Hz | two smartwatches, 100 Hz | wrist, pocket, leg; 20 Hz |
| Labels | 75 activities | 616 sets with repetition counts; 3-D pose | 12 workouts |
| Format, size | MATLAB, 3.1 GB | NumPy and CSV, 3.6 GB | CSV, 475 MB |
| License | CDLA-Permissive-2.0 | MIT | CC BY 4.0 |
| Used for | comparing the gate models (Table 2); training the gate on the wearable | repetition counting, form rules and the gating benchmark (Tables 3 to 5); cross-dataset test; training the gate on the wearable | a within-dataset check of the random forest only |

Every result is reported on subjects who took no part in the training or calibration behind it.
RecGym's signals are normalized to [0, 1], so it is never mixed with the other two. RecoFit is
severely imbalanced and its sensor sits on the forearm, not the wrist; MM-Fit has only 10
subjects.

A fourth source is a pilot recording with our own wearable by one team member: three sets of
ten repetitions per exercise, short sets with a scripted fault, and two minutes of non-exercise
movement. No video is stored.

## 3. Data Processing and Preparation

Three loaders convert the source formats into one schema in SI units, written as one Parquet
file per recording (314 files). The 97 original activity labels are mapped to six classes: curl,
press, raise, squat, other exercise, and idle. All streams are resampled to 50 Hz, the rate of
our device, and cut into two-second windows every second. Evaluation keeps the 597,453 windows
in which at least 80% of the samples share one label. Each window is stored twice: as the raw
100-by-6 signal for the neural network, and as 63 engineered features for tree models (nine
statistics, including dominant frequency and the autocorrelation peak, on the six axes and the
acceleration magnitude). Pose data is centred on the hips, scaled by torso length, smoothed, and
reduced to joint angles.

The workflow uses NumPy, pandas, PyArrow, SciPy and DuckDB. Recordings are processed in
parallel, so memory stays near 3 GB and the feature build takes about 35 seconds; at about 7 GB
of raw data we did not need Dask or Spark. The environment is locked, the seed is fixed, and
every step is one Makefile target.

## 4. Exploratory Data Analysis

Four findings shaped later decisions. *Class imbalance:* in RecoFit, idle time outweighs lateral
raise by more than 100 to 1, and the four target exercises are 6.5% of recorded time (Figure 1),
so we report macro-F1 and train with class weights. *How much a gate can save:* only 25% of
MM-Fit recording time falls inside an exercise set. *Signal structure:* repetitions are a regular
pattern with a period of one to two seconds, while movement between sets is irregular but just
as large, so motion energy alone cannot separate them. *Pose angles:* MM-Fit's 3-D pose
compresses joint angles (the elbow moves between about 94° and 133° in a curl), so thresholds
written from anatomy fail on this data.

![Bar chart of minutes per class and dataset on a log scale](../../reports/figures/data_profile_minutes.png){width=4.6}

**Figure 1.** Minutes per class and dataset (log scale).

## 5. Methodology and System Architecture

Figures 2 and 3 show the system. The wearable (a Seeed XIAO ESP32-S3 microcontroller with a
Bosch BMI160 IMU, about $35 in parts with battery, band and printed case) samples at 50 Hz and
classifies the last two seconds every half second. This is the activity recognition: the network
recognizes one thing, exercise or not, and that decision is the gate. It opens after one second
of detected exercise, closes after six seconds of idle, and is sent to the laptop over Bluetooth Low Energy. While the gate is open, a
Python application captures webcam frames, runs MediaPipe pose estimation, computes joint
angles, segments repetitions, applies the rules, and shows a count and one cue per repetition.
The laptop also keeps the last two seconds of camera frames while the gate is closed and
processes them first when it opens (the *frame buffer*, Section 7.4). Which exercise is being
done is chosen in the application.

![System architecture diagram](figures/architecture.png){width=6.3}

**Figure 2.** System architecture. The dashed arrow is the feedback path to the wearable.

![The wearable with its lid off](../slides/assets/device_open.jpg){width=2.5} ![The coach page of the application](../slides/assets/coach_page.jpg){width=3.2}

**Figure 3.** The wearable with its lid off, and the application's coach page (a practice
session without the wearable connected).

Three gate models are compared, each for a reason. The *baseline* is a threshold on the variance
of acceleration magnitude: the simplest gate that could work, which a model must beat to earn
its place in the microcontroller's memory. The *comparison* is a random forest (scikit-learn;
Pedregosa et al., 2011) with 200 trees on the 63 features: a strong standard model that shows
how good a gate can be on this data, but runs only on a laptop. The *deployed* model is a
one-dimensional convolutional network (CNN) on the raw window, with 6,390 parameters, trained in
Keras with rotation augmentation. Only it can be quantized to 8-bit integers (int8) and run on
the microcontroller.

Repetitions are counted from pose as excursions of each exercise's main joint angle. Form is
judged by 16 rules that each compare one measurement of a repetition, such as trunk lean, with a
threshold. The rules are a supporting part of the system, written from anatomy without an
expert.

## 6. Baselines, Comparisons and Refinement

The gate models are compared with each other; the gated system is compared with always-on
vision on identical recordings. Four refinements were made. The pose repetition counter used
fixed angle thresholds and counted nothing on MM-Fit; thresholds that adapt to the recent range of the angle fixed this. Rule
thresholds are now calibrated per pose source and judged on subjects who took no part in the
calibration. Converting the CNN to int8 cost 0.5 points of macro-F1, under our two-point limit,
so quantization-aware training was not needed. The frame buffer was added after the gating
benchmark showed that a gated system loses the first repetition of a set. Hyperparameter tuning
and ablations were not carried out.

## 7. Evaluation and Results

All results are on subjects the model never saw in training, and are generated by scripts into
`reports/`.

### 7.1 The gate

**Table 2.** Exercise-in-progress detection on RecoFit, 94 subjects in five subject-grouped
folds, 276,080 windows (`reports/loso_*_active_recofit*.md`).

| Model | Accuracy | Macro-F1 | Exercise windows detected | Idle windows called exercise |
|---|---|---|---|---|
| Energy threshold (baseline) | 0.688 | 0.668 | 50% | 17% |
| Random forest (comparison) | 0.872 | 0.867 | 79% | 7% |
| CNN, as trained | 0.840 | 0.837 | 80% | 13% |
| **CNN, int8, on the wearable** | **0.835** | **0.832** | **80%** | **14%** |

![Bar chart of macro-F1 for the four gate models](figures/gate_models.png){width=5.0}

**Figure 4.** Macro-F1 of the gate models on held-out subjects.

Both learned models clearly beat the baseline. The forest leads the CNN by three points, but
the two detect the same share of exercise; the difference is false openings. A missed window can
lose a repetition, while a false opening only wastes frames, so on the costlier error the
deployed model is level with the forest.

Recognizing *which* exercise is being done was tested offline with the forest. It generalizes to
new people (macro-F1 0.950 on MM-Fit) but not across sensor placements: trained on RecoFit's
forearm sensor and tested on MM-Fit's wrist sensor, it falls to 0.333. Our wearable is a third
placement, so its model is trained on both datasets and the exercise is chosen in the
application.

### 7.2 Repetition counting

**Table 3.** Repetition counting per exercise on MM-Fit, all 21 workouts and 10 subjects
(`reports/rules_validation.md`, `reports/baseline_repcount.md`). Error is the mean absolute
difference per set from the labelled count.

| Exercise | Sets | Labelled repetitions | Counted from pose | Pose error (sets exact) | Wrist peak-detection baseline error |
|---|---|---|---|---|---|
| Curl | 59 | 599 | 586 | 0.22 (92%) | 0.69 |
| Press | 60 | 598 | 540 | 0.97 (5%) | 3.66 |
| Raise | 56 | 559 | 557 | 0.04 (98%) | 1.87 |
| Squat | 64 | 639 | 637 | 0.03 (97%) | 3.71 |
| All four | 239 | 2,395 | 2,320 | | |

Pose-based counting is close to exact for three of the four exercises. In the press the counter
loses about one repetition per set.

### 7.3 Form rules

No dataset labels form faults for our exercises, so each rule is tested in two ways on the 2,320
repetitions of Table 3. The pass rate is measured on the repetitions as recorded: MM-Fit does not
say that its participants used correct form, and we *treat* every repetition as correct. The
detection rate is measured after a synthetic fault is applied, which shows that a rule responds
to the change, not that it catches faults as people make them; it is limited evidence. Each
group of two subjects is judged with thresholds calibrated on the other eight. A rule *works*
when it passes at least 90% of unmodified repetitions and detects at least 90% of the faults.

**Table 4.** Form rules on MM-Fit 3-D pose: pass rate on unmodified repetitions / detection rate
with the synthetic fault (`reports/rules_heldout.md`).

| Synthetic fault | Rule | Repetitions | Thresholds from anatomy | Calibrated, held-out subjects | Works |
|---|---|---|---|---|---|
| Curl, range × 0.7 | `CURL_PARTIAL_ROM` | 586 | 0.000 / 1.000 | 0.901 / 0.814 | no |
| Curl, elbow shifted | `CURL_SWING` | 586 | 1.000 / 1.000 | 0.911 / 1.000 | yes |
| Curl, speed × 2 | `CURL_TOO_FAST` | 586 | 0.642 / 1.000 | 0.939 / 0.978 | yes |
| Press, no lockout | `PRESS_NO_LOCKOUT` | 540 | 0.000 / 1.000 | 0.933 / 0.859 | no |
| Press, trunk lean 25° | `PRESS_TRUNK_LEAN` | 540 | 0.420 / 1.000 | 0.926 / 0.957 | yes |
| Raise, bent elbow | `RAISE_BENT_ELBOW` | 557 | 0.104 / 1.000 | 0.892 / 0.108 | no |
| Raise, partial | `RAISE_PARTIAL` | 557 | 1.000 / 0.363 | 0.910 / 1.000 | yes |
| Squat, shallow | `SQUAT_SHALLOW` | 637 | 0.463 / 0.936 | 0.845 / 0.837 | no |
| Squat, trunk lean 25° | `SQUAT_FORWARD_LEAN` | 637 | 1.000 / 0.192 | 0.920 / 0.987 | yes |
| Squat, knee valgus | `SQUAT_KNEE_VALGUS` | 637 | 0.931 / 0.557 | 0.937 / 0.529 | no |
| Squat, speed × 2 | `SQUAT_TOO_FAST` | 637 | 0.143 / 1.000 | 0.942 / 1.000 | yes |

With thresholds written from anatomy only one rule works. After calibration, **6 of 11 rules
work on held-out subjects** (7 of 11 when the same subjects are used for calibration and
judging). What does not transfer is the threshold, between pose sources and, to a lesser degree,
between people.

### 7.4 Gated versus always-on vision

This is the test of the hypothesis. The 21 MM-Fit workouts are cut into 81 *exercise blocks*:
the sets of one exercise with the rest between and around them. They cover all 10 subjects and
5.1 hours, and only 28.3% of the frames lie inside a set. Each block is replayed with every
frame processed (always-on) and once per gate. The learned gates are trained without the two subjects they gate, and the CNN is run
exactly as the firmware runs it.

**Table 5.** Gated against always-on vision, 81 blocks, 2,342 always-on repetitions inside
labelled sets (`reports/gating_heldout.md`). "Count error" is the mean absolute error per set
against the labelled count.

| Gate | Frames processed | Always-on repetitions kept | Missed (first of a set) | Same feedback | Count error | Counted outside sets |
|---|---|---|---|---|---|---|
| Always-on (baseline) | 100% | (reference) | | | 0.42 | 430 |
| Ideal gate (the labelled sets) | 28.2% | 96.2% | 88 (25) | 94.9% | 0.33 | 0 |
| Energy threshold | 57.4% | 82.2% | 418 (90) | 96.9% | 1.98 | 261 |
| Random forest, held out | 35.7% | 83.9% | 378 (157) | 96.6% | 1.81 | 92 |
| CNN, int8, held out | 54.6% | 93.6% | 151 (88) | 97.5% | 0.91 | 175 |
| **CNN, int8, held out, 2 s frame buffer** | **59.3%** | **97.3%** | **64 (38)** | **97.9%** | **0.57** | **200** |
| CNN, int8, held out, 4 s frame buffer | 63.5% | 98.8% | 28 (12) | 98.3% | 0.46 | 224 |

With the gate alone (Figure 5), the system skips 45% of the frames but loses 6.4% of the repetitions, and
more than half of those (88 of 151) are the first repetition of a set: the gate needs a moment
of movement before it opens. Even the ideal gate loses repetitions this way. The model flashed
on the wearables saw most of these subjects in training, so it is not a headline; it behaves
the same (93.5% at 47.6% of the frames).

The frame buffer recovers most of the loss. With two seconds, the setting the application runs,
the gated system keeps 97.3% of the repetitions with the same feedback on 97.9% of them, on
59.3% of the frames. Four seconds keeps slightly more but makes the live video lag. Always-on
vision is not a gold standard: it counts 430 repetitions outside the labelled sets, and the
gated system fewer than half as many. Two things remain short of the hypothesis: the count
error per set is 0.57 against 0.42, and an ideal gate would need about 31% of the frames.

![Bar charts of frames processed and repetitions kept for four gates](figures/gated_vs_always_on.png){width=6.0}

**Figure 5.** Frames processed and always-on repetitions kept, from Table 5.

The benchmark measures frames, not processor time. On the demonstration laptop, reading the
webcam takes 25.7% of one processor core and pose estimation on every frame 65.3%, at 12.8 ms
per frame (`reports/pose_cost.md`); 59.3% of the frames is then about 49% of one core.

### 7.5 On the device

The int8 model is 16.8 KB, uses 6.2 KB of a 40 KB working-memory budget, and runs in 13.4 ms,
under 3% of the half second between inferences (`reports/device.md`). Five wearables were built;
they stream at 50 Hz without dropped samples.

### 7.6 Pilot on our own wearable

The pilot is one person, who is also a developer. The takes were replayed with the gate state
the wearable sent and the two-second frame buffer; the sets were marked by hand.

**Table 6.** Pilot takes of three sets of ten repetitions (`docs/STATUS.md`, 2026-12-05). Counts
for curl, press and raise are per arm, left / right.

| Exercise | Always-on: counted in the sets | Always-on: counted in the rests | Gated: counted in the sets | Gated: counted in the rests | Frames processed, gated |
|---|---|---|---|---|---|
| Curl | 30 / 30 | 7 | 30 / 30 | 0 | 71% |
| Press | 30 / 30 | 11 | 30 / 30 | 7 | 72% |
| Raise | 30 / 30 | 8 | 30 / 30 | 3 | 73% |
| Squat, dumbbells at the chest | 27 of 30 | 0 | 10 of 30 | 0 | 46% |

For curl, press and raise the system works on our own sensor: every repetition was counted,
180 of 180 counting both arms, on 71 to 73% of the frames, with 10 counts between sets against
26 for always-on. The link held 50.0 Hz with no dropped samples, and the cue appeared a median
of 47 ms after a repetition ended (largest 63 ms over 148 cues), well under our 500 ms target.

The squat exposed a limit of a wrist sensor: with the dumbbells held at the chest the wrist
hardly moves and the gate stays closed. In the fault sets every rule fired on its scripted
fault, but the press and raise rules also cue on clean repetitions, because only the curl rules
have webcam thresholds.

## 8. Discussion, Applications and Limitations

The results support the objective. A learned gate clearly beats an energy threshold on new
people, and the version small enough for a $35 wearable gives up accuracy only through false
openings. Pose-based counting is accurate for three of four exercises. The rules are not our
main contribution and were written without an expert, yet six of eleven pass our test once
calibrated.

The hypothesis is answered more precisely than yes or no. Gated vision does not give *the same*
feedback as always-on vision, but with a two-second frame buffer it comes close, on 59.3% of the
frames. Two findings changed our view of the problem: even a perfect gate loses the start of a
set, so a gated system needs a frame buffer; and always-on vision is not the ideal to be
matched, because it gives feedback on movements between sets.

Beyond home fitness, the design could track range of motion between physical-therapy visits,
and a cheap sensor that gates an expensive model is a general pattern for saving energy and
limiting recording.

The main limitations are data and labels. Only 10 subjects have pose data, and none of the
public sensors is ours. There are no real fault labels, so rule sensitivity rests on synthetic
faults. Live testing so far is a pilot with one person. The benchmark measures frames on stored
pose, and the frame buffer's cost in the live application is not measured. A wrist sensor
misses movements that keep the wrist still, and rule thresholds must be set for each camera.

On privacy, gating reduces the time the camera is analyzed, and team video never leaves its
owner's machine. FormCoach is a training aid, not a medical device.

## 9. Conclusion and Future Work

We set out to show that form feedback for unsupervised strength training can be built from
inexpensive consumer hardware, and we built it: a reproducible pipeline over three public
datasets, three gate models, a pose and rules pipeline, firmware, five wearables at about $35
each in parts, and a live application. On unseen subjects the gate on the wearable reaches
macro-F1 0.83 against 0.67 for the baseline and runs in 13.4 ms. On whole workouts the gated
system keeps 97.3% of the repetitions on 59.3% of the camera frames, and on our own wearable it
counted every repetition of three exercises in a one-person pilot. It is not a product yet: it
needs testing with more people, a second signal for movements that keep the wrist still, and
rules reviewed by an expert. Further extensions are automatic exercise recognition, a learned
fault classifier if labels become available, and more exercises.

## 10. Team Contributions

- **Robert Ashe (group leader):** system architecture and repository; data pipeline; gate models
  and evaluation harness; rules engine; firmware; assembly and testing of the wearables; the
  pilot recordings; report and presentation drafts.
- **Christian Byars:** live webcam application; first MediaPipe runs; labelled webcam test sets
  and the provisional webcam thresholds.
- **Ruby Rios Ramirez:** form-feedback rules and the exercise and health perspective behind them
  (which faults matter and how the coaching messages are worded); revision and submission of the
  report outline.
- **Bryce Hall:** project scoping and the pitch presentation; took part in the wearable build and
  bench-testing sessions; review and editing of the outline and report draft.
- **Rochelle Reyes:** project scoping and the pitch presentation; took part in the wearable build
  and bench-testing sessions; review of the outline and of the pose and form-feedback sections.

### Author biographies

**Robert Ashe** started out as an automotive mechanic, and the habits of that trade carried over
into computer science, where he earned a B.S. in Computer Science, summa cum laude, at San Diego
State University. He is now an M.S. student in Big Data Analytics at SDSU, a funded fellow in
SCIBER-CT, SDSU's NSF Research Traineeship (NRT) program in AI and robotics for construction, and
a research assistant in the Data-informed Construction Engineering (DiCE) Lab. His research
interests are automation in construction, evidential deep learning and autonomous digital twin
maintenance: a co-author of BIM2RDT (Automation in Construction, 2026), he is extending that work
with uncertainty-aware deep learning so that LiDAR-equipped robots can keep a construction site's
digital twin current as the project is built. Outside the lab, he is the founder of LARK Business
Services, an AI-native platform that helps payment consultants analyze merchant card-processing
statements and draft proposals, and of Auditory Learning Machines (formerly Car Sounds), a
venture supported by SDSU's ZIP Launchpad that records audio from real vehicles with custom
circuit boards and 3D-printed recorders to train models that hear when something is wrong with a
car. He works mainly in Python, with PyTorch, scikit-learn, XGBoost, Optuna and pandas for machine
learning, builds full-stack systems with FastAPI, Next.js, React, TypeScript, PostgreSQL and
Docker, and writes C++ firmware for ESP32 microcontrollers and designs enclosures in Fusion 360.
On FormCoach, he led the team and built the wearable's hardware, firmware and system
architecture.

**Christian Byars** is a Research Assistant at the San Diego State University Climate
Informatics Lab (SCIL) and a first year M.S. student in Big Data Analytics at SDSU. He holds a
bachelor's degree in computer science and is a NOAA CESSRST-II Fellow. His work bridges AI/ML,
data science, and climate science, with a focus on AI weather forecasting. He builds and runs
these models on high performance computing infrastructure and analyzes their large scale outputs
against observational and reanalysis data. He works mainly in Python, with PyTorch, xarray,
pandas, Docker, and Kubernetes, and he also develops full-stack web tools using FastAPI, React,
and Next.js to visualize and share analytics results.

**Rochelle Reyes.** Rochelle's experience with data began as a medical administrative officer at
a small clinic, where she managed administrative responsibilities and prepared reports on
clinic productivity and operational efficiency. She later became the Data Quality Manager at Kimbrough Ambulatory Care
Center at Fort Meade, gaining valuable experience managing and analyzing large volumes of
healthcare data. In her current role as a Data Analyst, Rochelle works with SAP, BOXI, Tableau,
and other data visualization tools to support data-driven decision-making. As a first-semester
student in the Master's in Big Data Analytics program, she has expanded her technical knowledge
through exposure to GitHub, WordCloud, SQL, NoSQL, Python, R, AWS, ArcGIS, Gephi, and video
production tools. Rochelle is excited to continue building her analytical and technical skills
and exploring new technologies throughout the remainder of the program.

**Ruby Rios Ramirez.** [TO ADD: biography, written by Ruby.]

**Bryce Hall** is a first-year M.S. student in Big Data Analytics at San Diego State University, where he earned his B.S. in Applied Mathematics in 2018. He is a United States Marine Corps veteran with an extensive professional background in construction, carpentry, project estimating, and small business ownership. His experience in the trades has developed his practical approach to problem-solving, analytical reasoning, and troubleshooting complex systems. Through his graduate studies, he is expanding his technical skills in Python, SQL, data analysis, machine learning, and artificial intelligence. His interests include applied mathematics, machine learning engineering, and the development of intelligent autonomous systems. On FormCoach, he contributed to project scoping, the pitch presentation, wearable assembly and bench testing, and the review and editing of project documentation.

## 11. References

Bazarevsky, V., Grishchenko, I., Raveendran, K., Zhu, T., Zhang, F., & Grundmann, M. (2020).
*BlazePose: On-device real-time body pose tracking* (arXiv:2006.10204). arXiv.
https://doi.org/10.48550/arXiv.2006.10204

Bian, S., & Lukowicz, P. (2025). *RecGym: Gym workouts recognition dataset with IMU and
capacitive sensor* [Data set]. UCI Machine Learning Repository. https://doi.org/10.24432/C5PW4K

David, R., Duke, J., Jain, A., Janapa Reddi, V., Jeffries, N., Li, J., Kreeger, N., Nappier,
I., Natraj, M., Wang, T., Warden, P., & Rhodes, R. (2021). TensorFlow Lite Micro: Embedded
machine learning for TinyML systems. *Proceedings of Machine Learning and Systems, 3*, 800–811.

Jacob, B., Kligys, S., Chen, B., Zhu, M., Tang, M., Howard, A., Adam, H., & Kalenichenko, D.
(2018). Quantization and training of neural networks for efficient integer-arithmetic-only
inference. In *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition*
(pp. 2704–2713). https://doi.org/10.1109/CVPR.2018.00286

Morris, D., Saponas, T. S., Guillory, A., & Kelner, I. (2014). RecoFit: Using a wearable
sensor to find, recognize, and count repetitive exercises. In *Proceedings of the SIGCHI
Conference on Human Factors in Computing Systems* (pp. 3225–3234). ACM.
https://doi.org/10.1145/2556288.2557116

Parmar, P., Gharat, A., & Rhodin, H. (2022). Domain knowledge-informed self-supervised
representations for workout form assessment. In *Computer Vision – ECCV 2022* (pp. 105–123).
Springer. https://doi.org/10.1007/978-3-031-19839-7_7

Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., … Duchesnay,
É. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research,
12*, 2825–2830.

Strömbäck, D., Huang, S., & Radu, V. (2020). MM-Fit: Multimodal deep learning for automatic
exercise logging across sensing devices. *Proceedings of the ACM on Interactive, Mobile,
Wearable and Ubiquitous Technologies, 4*(4), 1–22. https://doi.org/10.1145/3432701

## 12. Appendix and Reproducibility

All code, firmware and documentation are in the public repository,
https://github.com/nthPerson/BDA696_Group_Project, with no raw datasets, team video or
credentials. From a fresh clone, `make setup`, `make data`, `make features`, `make train-gate`
and `make eval` regenerate every table under `reports/`, and `make demo` runs the pipeline on a
recorded session without hardware. Each report records its command, commit and seed.

**Table 7.** Changes since the first draft, in response to the instructor's feedback.

| Feedback on the first draft | What changed | Where |
|---|---|---|
| Test gating on longer recordings with rest, with the deployed CNN gate; report frames, missed repetitions, feedback agreement | 5.1 hours of whole workouts with held-out subjects replace the 30-second clip, whose result is withdrawn (its IMU stream was not resampled to 50 Hz) | Section 7.4, Table 5 |
| Separate the subjects that set rule thresholds from those that judge them; per-rule results; state the assumptions | Calibrated on eight subjects, judged on the other two, per rule; both assumptions stated | Section 7.3, Table 4 |
| Per-exercise tables with counts | Sets and repetitions per exercise | Tables 3 and 6 |
| Say which dataset feeds which task | A "Used for" row | Table 1 |
| Processor load and latency with frames processed | Pose cost, inference time, cue delay | Sections 7.4 to 7.6 |
