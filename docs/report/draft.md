<!--
Team notes (not part of the submission; delete before export).

First Draft of the written report, generated 2026-11-12 from the approved outline
(docs/report/outline.md) and the files under reports/. Rules for editing:

- Every number comes from a file under reports/ (named next to each table) or from the device
  self-test logs under reports/logs/. Recall and false-open rates in Table 4 are computed from the
  pooled confusion matrices in those reports. Do not type in a number that no script produced.
- [TODO] = information only the team has. [TBD] = a measurement that has not been run yet.
- Open [TODO]s: one-paragraph biography per co-author (required for the final report, end of Section 10),
  and whether the course needs a statement on AI-assisted development (most of the code was
  written with Claude Code, see docs/STATUS.md).
- Revised 2026-12-04 after the instructor's feedback on the first draft: held-out rule
  calibration (Table 7), per-exercise repetition counts (Table 6), which dataset feeds which task
  (Table 1b), gating on whole workouts with held-out subjects (Section 7.5).
- Open [TBD]s, all from Robert's pilot recording (docs/howto/pilot-recording.md): pose cost per
  frame (reports/pose_cost.md, Section 7.6), feedback latency (reports/latency.md, Section 7.6),
  gating with the wearable's own gate on our takes (reports/gating_pilot.md, Section 7.7), public-trained
  gates on our sensor (reports/transfer.md, Table 10), battery life. Not planned any more and to
  be stated as not done: pose-model ablation, CNN on the exercise task, Optuna tuning, the
  remaining EDA figures (Section 4).
- Figures: Figure 4 (architecture) is drawn by docs/report/figures/make_architecture.py. The others are the
  generated PNGs under reports/figures/ and are linked by relative path, which renders on GitHub
  and in the VS Code preview. If the text is pasted into Word or Google Docs, insert the PNGs by hand.
- Section 10: the bullets for Ruby, Rochelle and Bryce were written at Robert's direction on
  2026-11-18. Each member should read their own bullet and correct it before submission.
-->

# FormCoach: Wrist-IMU-Gated Pose Estimation for Per-Repetition Exercise Form Feedback

*First Draft*

| | |
|---|---|
| **Authors** | Robert Ashe (group leader), rashe7414@sdsu.edu · Christian Byars, cbyars9785@sdsu.edu · Ruby Rios Ramirez, rriosramirez5574@sdsu.edu · Bryce Hall, bhall4430@sdsu.edu · Rochelle Reyes, rreyes2818@sdsu.edu |
| **Group name** | FormCoach |
| **Course** | BDA 696, Processing and Modeling Big Data, San Diego State University, Fall 2026 |
| **Instructor** | Professor Ryan Lafler |
| **Repository** | https://github.com/nthPerson/BDA696_Group_Project (public) |

## Abstract

People who lift weights alone get no feedback on their form. Camera-based pose estimation can
judge form, but running it continuously is the largest computing cost on an ordinary laptop and
keeps a camera recording when nothing is happening. FormCoach tests whether a low-cost wrist
sensor can decide *when* the camera needs to look. A wearable built by the team (a Seeed XIAO
ESP32-S3 microcontroller with a Bosch BMI160 six-axis inertial measurement unit, or IMU) runs a
small 8-bit neural network that detects "exercise in progress" and sends that signal over
Bluetooth Low Energy to a Python application. Only while this gate is open does the laptop run
MediaPipe pose estimation on the webcam, compute joint angles, segment repetitions, and apply
biomechanical rules that flag faults such as elbow swing on a curl. The scope is four dumbbell
exercises: bicep curl, overhead press, lateral raise and squat.

The learned components are trained and evaluated on three public datasets: RecoFit (94 subjects,
79 hours of forearm IMU data), MM-Fit (10 subjects, smartwatch IMU with synchronized 3-D pose and
repetition counts) and RecGym (10 subjects, 4.7 million rows). A reproducible workflow converts
their three file formats into one Parquet schema in SI units, resamples to 50 Hz, and produces
597,453 labelled two-second windows with 63 engineered features each. On subjects never seen in
training, a random forest detects exercise with macro-F1 0.87 on RecoFit, against 0.67 for a
motion-energy threshold; a 6,390-parameter convolutional network reaches 0.84, and 0.83 after 8-bit
quantization. The quantized model occupies 16.8 KB and runs in 13.4 ms on the microcontroller.
Pose-based repetition counting is within 0.25 repetitions per set for three of the four exercises.
The main claim was tested on 5.1 hours of whole MM-Fit workouts, with the gate trained without
the people it was tested on. With the firmware's settings the quantized gate skipped 45% of the
camera frames but the system lost 6% of the repetitions that always-on vision counted, mostly
the first repetition of a set. With a four-second frame buffer, a setting chosen without the test
subjects, it reproduced 98.8% of the repetitions with the same feedback on 98.3% of them while
processing 64% of the frames; it counted as accurately as always-on vision against the labelled
counts and gave half as much feedback during rest. Rule thresholds written from anatomy fired on
nearly every correct repetition; after calibration, 6 of 11 rules work on subjects held out of
the calibration. Processor cost per frame, feedback latency and transfer to the team's own
sensor come from a one-person pilot recording [TBD]. The contribution is an open reference
design for sensor-gated vision on commodity hardware, with its limits measured.

**Keywords:** wearable inertial sensing; human activity recognition; pose estimation; TinyML;
sensor-gated computer vision; exercise form feedback

## 1. Introduction, Background and Objectives

**Problem and motivation.** Strength training at home is mostly unsupervised. The common form
faults (partial range of motion, swinging the weight, leaning the trunk, knees collapsing inward,
rushed tempo) are visible to an observer but not to the person lifting. Vision-based coaching can
see them, but pose estimation on every frame is the dominant cost on a laptop without a graphics
card, and an always-on camera records far more than the task needs. Wrist sensors have the
opposite profile: smartwatches detect and count exercise cheaply, but cannot judge posture. This
project combines the two, using the cheap sensor to decide when the expensive model runs.

**Background.** Morris et al. (2014) showed with RecoFit that one arm-worn IMU can find, recognize
and count gym exercises. Strömbäck et al. (2020) released MM-Fit, which pairs smartwatch IMU data
with video and 3-D pose, and Bian et al. (2022) added capacitive sensing to IMU-based gym
recognition (the RecGym data). Deep models on raw sensor windows are now standard for activity
recognition (Ordóñez & Roggen, 2016; Wang et al., 2019). On the vision side, BlazePose, the model
behind MediaPipe, tracks body landmarks in real time on a CPU (Bazarevsky et al., 2020). TensorFlow
Lite Micro (David et al., 2021) and integer-only quantization (Jacob et al., 2018) make it possible
to run small networks on microcontrollers. Learned form assessment exists, but its labels cover
only a few barbell lifts and are access-restricted (Parmar et al., 2022), which is why we do not
train a fault classifier.

**Users.** The intended user trains alone with light dumbbells and a laptop. A second audience is
engineers building battery- or privacy-sensitive vision systems, for whom the same pattern applies:
a cheap always-on sensor decides when an expensive model runs.

**Objectives.** The primary objective is an end-to-end system in which a wrist-worn gate model
wakes a pose pipeline that gives feedback on each repetition. The hypothesis under test is that
*sensor-gated vision produces the same per-repetition feedback as always-on vision while processing
a fraction of the camera frames on a laptop CPU.* Four supporting objectives follow from it: a gate
that generalizes to people it has not seen, accurate repetition segmentation, rules that pass
correct repetitions and flag faulty ones, and an 8-bit (int8) model that fits and runs in real
time on the microcontroller.

**Approach.** Every learned component is trained and evaluated on public data, and the whole
pipeline runs on recorded sessions without hardware (`--source replay`), so the hardware never
blocks the analysis. Only the gate is learned. Form judgement is rule-based on top of a pretrained
pose model, because no public dataset labels form faults for our exercises. A short recording
session with our own wearables is a validation set for transfer to our sensor, not training data.

## 2. Data Sources and Acquisition

Table 1 summarizes the three public datasets. Together they hold about 29 million six-axis IMU
samples from 114 subjects, well above the course guideline of 25,000 observations by 15 features.

**Table 1.** Public datasets used (`reports/data_profile.md`).

| | MM-Fit | RecoFit | RecGym |
|---|---|---|---|
| Source | mmfit.github.io (Strömbäck et al., 2020) | Microsoft GitHub repository, Git LFS (Morris et al., 2014) | UCI ML Repository (Bian & Lukowicz, 2025) |
| Subjects | 10 | 94 | 10 |
| Recordings | 21 workouts, 13.7 h per watch | 126 lab visits, 79.4 h | 50 sessions, 3 sensor positions, 65.3 h |
| IMU | two smartwatches, 100 Hz, m/s² and rad/s | right forearm, 50 Hz, g and deg/s | wrist, pocket, leg; 20 Hz, normalized |
| Other modalities | phones, earbud, 2-D and 3-D pose at 30 fps, RGB-D video | none used | body capacitance (dropped) |
| Labels | 616 sets with start, end, activity and repetition count | 75 activity labels, repetition counts on many segments | 12 workout labels |
| Format and size | per-workout NumPy arrays and a CSV; 1.74 GB archive, 3.6 GB extracted; video 40.8 GB | two MATLAB v5 files, 1.57 GB each | one 475 MB CSV, 4,703,320 rows |
| License | MIT (video CC BY 4.0) | CDLA-Permissive-2.0 | CC BY 4.0 |
| Role | pose, repetition counts, cross-dataset test | gate and exercise-recognition training | within-dataset robustness check |

**Table 1b.** Which dataset is used for which task. "Held-out" always means subjects that took no
part in training or calibration for the number reported.

| Task | Trained or calibrated on | Evaluated on | Results |
|---|---|---|---|
| Gate, exercise in progress (model comparison) | RecoFit, training subjects | RecoFit, held-out subjects | Table 4 |
| Gate and exercise recognition, per dataset | each dataset alone, training subjects | the same dataset, held-out subjects | Table 5 |
| Gate and exercise recognition, across datasets | RecoFit | MM-Fit | Table 5 |
| Gate on the wearable (deployed int8 CNN) | RecoFit and MM-Fit together | on-device timing and memory | Table 9 |
| Repetition counting | nothing is trained (adaptive thresholds) | MM-Fit: pose and watch IMU against the labelled counts | Table 6 |
| Form rules | MM-Fit 3-D pose, calibration subjects | MM-Fit 3-D pose, held-out subjects | Table 7 |
| Gated against always-on vision | RecoFit, and MM-Fit without the held-out subjects | MM-Fit workouts of the held-out subjects | Section 7.5 |
| Transfer to our sensor | public data only | team recordings | Section 7.7 |

RecGym appears in one place only: the within-RecGym rows of Table 5. Its signals are min–max
normalized to [0, 1] with no physical units, so it is never pooled with RecoFit or MM-Fit, never
used to train the gate that runs on the wearable, and never used for repetition counting, rules
or gating (it has no pose and no repetition counts).

**Why these data fit.** RecoFit provides the many-subject cohort that makes unseen-subject
evaluation meaningful. MM-Fit is the only public set we found with synchronized wrist IMU, pose
and repetition counts for all four of our exercises (squats, bicep curls, dumbbell shoulder press,
lateral shoulder raises). RecGym adds a third cohort with curl and squat.

**Acquisition.** One command per dataset (`make data DATASET=…`) downloads the files, verifies
SHA-256 checksums, and records URL, checksum, size, license and date in `data/MANIFEST.md`. Raw
data is never committed; small fixtures, including a 30-second MM-Fit session, are committed for
tests. The RecoFit files are Git LFS objects and must be fetched from the media endpoint. The UCI
copy of RecGym is served corrupt (its first 60 MB are zero bytes), so we fetch the authors' Kaggle
mirror of the same file.

**Quality concerns.** The RecoFit documentation claims over 200 participants, but the release
holds 94. Its classes are severely imbalanced, and 78 minutes carry junk labels such as device taps
and arm-band adjustment. Its sensor sits on the forearm, not the wrist. MM-Fit has only 10
subjects, lacks the left-phone stream in 15 of 21 workouts, and contains duplicated timestamps.
Every RecGym signal is min–max normalized to [0, 1] without timestamps, so physical units and
gravity cannot be recovered; RecGym is therefore evaluated only within itself and never mixed with
the SI-unit data. We have not yet downloaded the MM-Fit video: the 3-D pose that the MM-Fit authors
derived from it is sufficient for the pose pipeline so far.

**Team recordings.** The plan was about one hour from five team members wearing our device. What
the schedule allowed is a pilot by one team member (coded S1) with one wearable: for each
exercise a take of three sets of ten with rest between them, a short set with a scripted fault,
and two minutes of non-exercise movement, about 25 minutes in all [TBD: recorded on ...]. The
application stores the IMU stream, the gate state the wearable computed, and the pose
landmarks; no video is stored. One person who is also a developer is a check that the system
runs on our sensor, not a validation set, and Section 7.7 is labelled accordingly.

## 3. Data Processing and Preparation

**Ingest and conversion.** Three loaders (`scipy.io.loadmat` for the MATLAB structs, NumPy for the
arrays, pandas for the CSV) emit one schema: dataset, subject, session, device, placement, time in
seconds, three accelerometer axes in m/s², three gyroscope axes in rad/s, exercise label, set and
repetition identifiers. RecoFit is converted from g and deg/s; RecGym is tagged
`units = normalized`. MM-Fit streams and pose are placed on one clock per workout, fitted from the
video frame index and timestamp, and duplicated timestamps are dropped. The 75 RecoFit, 10 MM-Fit
and 12 RecGym labels are mapped to six canonical classes (curl, press, raise, squat, other, idle);
the original label is kept for traceability and junk-labelled spans are excluded. The output is one
Parquet file per visit or workout, 314 files in total, written in 41 seconds.

**Profiling and validation.** `formcoach data profile` generates a report of subjects, sessions,
minutes per label, sampling rate per device, missing modalities and duplicate timestamps. Schema
checks run as unit tests, and every generated report records its command, code commit and random
seed.

**Windowing and features.** All streams are resampled to 50 Hz, the device rate, with anti-alias
filtering. Two-second windows (100 samples by 6 channels) are cut every second. Each carries its
majority label and a purity score, and evaluation keeps windows that are at least 80% one label.
Nine statistics are computed on seven channels (the six axes and the acceleration magnitude |a|),
giving 63 features: mean, standard deviation, minimum, maximum, energy, dominant frequency
(0.3–8 Hz), spectral entropy, and the lag and height of the autocorrelation peak (0.3–3 s). The raw
window is stored beside the features, so tree models and the neural network read the same files.
The network's per-channel standardization constants are computed on training data and compiled
into the firmware, so the device and the laptop preprocess identically. Table 2 gives the result.

**Table 2.** Labelled windows after purity filtering (`reports/loso_*_active_*.md`).

| Dataset | Windows | Active | Idle |
|---|---|---|---|
| RecoFit | 276,080 | 120,800 | 155,280 |
| MM-Fit | 95,849 | 23,955 | 71,894 |
| RecGym | 225,524 | 100,078 | 125,446 |

**Pose processing.** Pose frames are centred on the hips and scaled by torso length, so that
measurements are comparable across people and camera distances. Frames whose required landmarks
are poorly visible are dropped, gaps of up to three frames are interpolated, and the series is
smoothed with a median and a Savitzky–Golay filter. Joint angles (elbow, shoulder abduction, hip,
knee, trunk inclination, knee tracking) are computed in degrees. The same code handles two
skeletons: MM-Fit's 17-joint 3-D pose and MediaPipe's 33 landmarks from a webcam.

**Scalability and tools.** The workflow uses NumPy, pandas, PyArrow, SciPy, DuckDB for queries over
Parquet, OpenCV, and `concurrent.futures` process pools. Each visit or workout is processed
independently, so memory stays bounded (about 3 GB peak, while a RecoFit file loads) and the
feature build parallelizes across cores (about 35 seconds for all datasets on 14 workers). We
considered Dask and PySpark; at about 7 GB of raw sensor data, partitioned Parquet with process
parallelism is sufficient and has fewer moving parts. The environment is pinned with a `uv`
lockfile, the seed is fixed (20260924), and each step is one Makefile target.

## 4. Exploratory Data Analysis

**Class imbalance.** Figure 1 shows minutes per canonical label on a log scale. In RecoFit, idle
time (2,642 minutes) outweighs lateral raise (23 minutes) by more than 100 to 1, and the four
target exercises together are 305 of 4,692 recorded minutes (6.5%). This is why macro-F1, which
weights every class equally, is the primary metric, why both learned models use class weights, and
why an "other exercise" class exists. RecGym has no press or raise, which limits it to curl and
squat.

![Figure 1](../../reports/figures/data_profile_minutes.png)

**Figure 1.** Minutes per canonical label and dataset (log scale).

**How much a gate can save.** In MM-Fit, only 210 of 823 recorded minutes (25%) fall inside a
labelled exercise set. A perfect gate on such a workout would therefore process about a quarter of
the camera frames, which sets the scale of the saving the hypothesis is about.

**Missingness and timing.** The left phone is absent in 15 of 21 MM-Fit workouts, and the earbud and
right-phone streams carry over a million duplicated timestamps each, against 21,000–28,000 on each
watch. The watches also run slightly fast (103–104 Hz against a nominal 100 Hz). We therefore use
only the two smartwatch streams, drop duplicates, and resample to a uniform 50 Hz grid.

**Signal structure.** Figure 2 shows a set of ten squats followed by rest. The repetitions appear
as a regular pattern with a period of about 1.5 seconds. The movement after the set is irregular
but just as large in amplitude. A threshold on motion energy cannot separate the two, which
motivates the periodicity features (dominant frequency, autocorrelation peak) and predicts the
energy baseline's main weakness, false openings (Section 7.1).

![Figure 2](../../reports/figures/data_profile_mmfit_example.png)

**Figure 2.** MM-Fit left-watch accelerometer around one set of ten squats (shaded).

**Repetition kinematics.** Figure 3 shows the main joint measurement per exercise over 2,320
MM-Fit repetitions. MM-Fit's 3-D pose, which is lifted from video, compresses joint angles: the
elbow moves between medians of 94° and 133° during a curl, and reaches a median of only 108° at
the top of a press, far from an anatomical lockout near 180°. Squat depth is bimodal, with modes
near 65° and 97° of knee angle. Repetitions are also quick, with median durations of 0.94 to
1.35 seconds. These findings drove two design changes described in Section 6.3: adaptive
segmentation thresholds, and rule thresholds calibrated per pose source.

![Figure 3](../../reports/figures/rules_validation_metrics.png)

**Figure 3.** Distribution of the primary joint measurement per exercise on MM-Fit repetitions
(degrees).

**Subject coverage.** Many RecoFit subjects performed only one or two of the four target
exercises, so per-subject scores for exercise recognition vary widely (median macro-F1 0.61,
minimum 0.27, against 0.80 pooled). We therefore report results pooled over folds and give the
per-fold spread beside them.

**Not produced.** The outline also planned a per-subject coverage heat map, a
cross-dataset comparison of gravity direction and feature distributions (PCA), and a feature
correlation matrix. The cross-dataset shift is so far measured only through the transfer
experiment in Section 7.2; these figures were dropped in favour of testing the main claim.

## 5. Methodology and System Architecture

**Architecture.** Figure 4 shows the two halves of the system. On the wearable, the IMU is sampled
at 50 Hz into a two-second buffer; every 0.5 seconds the int8 network classifies the buffer, and a
hysteresis rule opens the gate after two consecutive active windows (1 s) and closes it after 6 s
of idle. IMU samples and the gate flag are sent as Bluetooth Low Energy notifications. On the
laptop, a single Python process reads the IMU stream from Bluetooth, USB serial, or a recorded
session. While the gate is open it captures webcam frames, runs MediaPipe PoseLandmarker, computes
joint angles, segments repetitions, applies the rules, and shows the result on an overlay; a
feedback code is sent back to the wearable's LED. Every stage reads and writes the same Parquet
schemas, which is what allows the full pipeline to run on recorded sessions.

![Figure 4](figures/architecture.png)

**Figure 4.** System architecture. The dashed arrow is the feedback path to the wearable.

**Gate and exercise models.** The input is one two-second window. The gate output is binary
(exercise in progress or not); the exercise output is one of curl, press, raise, squat, other.
Three models are compared. The baseline is a threshold on the variance of |a| over the window,
with its one parameter chosen to maximize balanced accuracy on the training subjects. The second
is a random forest (scikit-learn; Pedregosa et al., 2011) with 200 trees and balanced class weights
on the 63 features. The third is a one-dimensional convolutional network (CNN) in Keras on the raw
window: three convolution layers (16, 32 and 32 filters) with max pooling, global average pooling,
and a dense softmax output, 6,390 parameters in total. The model on the device is a single
six-class network (the five exercise classes plus idle); the gate is open when it predicts any
class other than idle. It is trained with class weights, Adam and
early stopping, and with augmentation aimed at differences in sensor placement: random 3-D
rotation up to 30°, time warping, jitter and magnitude scaling. For deployment the CNN is converted
by post-training full-integer quantization to a TensorFlow Lite model, which is compiled into the
firmware and executed by TensorFlow Lite Micro.

**Repetition segmentation.** On the IMU, a band-pass filter (0.3–3 Hz) followed by peak detection
counts repetitions. On pose, a repetition is one excursion of the exercise's primary joint angle
between an enter and an exit threshold. The thresholds adapt to the 10th and 90th percentiles of
the last six seconds of that angle. Fusion accepts a repetition when the IMU and pose intervals
overlap by at least half.

**Rules engine.** Form rules are data, not code: a YAML file holds 16 rules across the four
exercises (for example `CURL_SWING`, `PRESS_NO_LOCKOUT`, `RAISE_OVER`, `SQUAT_SHALLOW`,
`SQUAT_KNEE_VALGUS`, and a tempo rule per exercise). Each rule compares one per-repetition
measurement with a threshold and returns a code, a severity, the measured value and a one-sentence
coaching message. A repetition can carry several faults.

**Why this design.** The gate is a well-posed supervised problem with a large amount of labelled
public data, and it must fit a 40 KB memory budget on the microcontroller; hence a very small CNN,
compared against a strong feature-based model. For form judgement there are no fault labels to
learn from, so transparent rules on a pretrained pose model are the approach that can be tested
honestly.

**Implementation.** The laptop side is a Python 3.11 package with a command-line interface
(`formcoach`), using scikit-learn, TensorFlow/Keras, MediaPipe, OpenCV, SciPy, pandas, PyArrow,
DuckDB, `bleak` for Bluetooth and `typer`. The firmware uses PlatformIO with the Arduino framework,
NimBLE and TensorFlow Lite Micro, and our own BMI160 driver. A suite of 378 automated tests runs
in continuous integration on Linux, macOS and Windows.

## 6. Baselines, Comparisons and Refinement

### 6.1 Comparisons

Six comparisons were planned, each against a defined baseline. Table 3 gives their status.

**Table 3.** Planned comparisons and their status in this draft.

| Component | Baseline | Alternatives | Status |
|---|---|---|---|
| Gate | motion-energy threshold | random forest, CNN, CNN int8 | done on identical unseen-subject folds (Table 4) |
| Exercise recognition | none (majority class is "other") | random forest; CNN | forest done (Table 5); CNN not done |
| Repetition counting | IMU peak detection | pose, IMU + pose fusion | peaks and pose done (Table 6); fusion on one session only |
| Rule thresholds | values written from anatomy | calibrated per pose source | both evaluated, calibrated ones on held-out subjects (Table 7) |
| System | always-on vision | energy gate, forest gate, int8 CNN gate, ideal gate | done on 5.1 h of whole workouts with held-out subjects (Tables 8 to 8c); on our own sensor [TBD] |
| Pose model | MediaPipe Lite | Full, Heavy | not done; only Lite was used |

### 6.2 Why these comparisons

The energy threshold is what a gate costs nothing to build, so beating it shows that a model earns
its place in the microcontroller's memory. Comparing the forest with the CNN weighs hand-crafted
features, which cannot be deployed as they are, against learned features that can be quantized to
run on the device. Comparing gated with always-on vision on identical recordings isolates the
effect of the gate on cost while holding the feedback fixed.

### 6.3 Refinements made so far

**Adaptive segmentation thresholds.** The first pose segmenter used fixed angles from anatomy
(for a curl, elbow below 60° then above 150°). Because MM-Fit pose compresses angles (Section 4),
these thresholds never fired and no repetition was counted. Replacing them with thresholds that
adapt to the recent range of the angle counted 2,320 repetitions against 2,395 labelled
(Section 7.3).

**Rule calibration per pose source.** For the same reason, range-of-motion rules written from
anatomy flagged nearly every correct repetition (Section 7.4). The evaluation command now writes a
second rules file whose thresholds sit at the 5th or 95th percentile of the correct-form MM-Fit
repetitions. The first webcam runs repeated the lesson on a third pose source: under the original
values, 0 of 54 curls by one team member were judged good. A provisional webcam rules file for the
curl was then tuned and checked on new labelled sets from the same person, where 16 of 16 strict
curls passed and 15 of 16 deliberately swung curls were flagged. A half-range set was inconclusive.
These webcam numbers come from one person in one session and are not a validation.

**Quantization.** We planned quantization-aware training if int8 conversion cost more than two
points of macro-F1. Post-training quantization cost 0.5 points (Table 4), so it was not needed.

**Like-for-like folds.** Training the CNN once per subject (94 times) was not affordable, so it is
evaluated on five subject-grouped folds. The baseline and the forest were re-run on exactly those
folds so that Table 4 compares models on identical test subjects.

**Gate settings and a frame buffer.** The gate's opening and closing delays were swept on whole
workouts together with a frame buffer that the first draft did not have (Section 7.5). The
buffer, not the delays, is what recovers the repetitions lost at the start of a set.

**Not done.** Hyperparameter tuning with Optuna, feature and augmentation ablations, and longer
CNN training (the fold models ran for 10 epochs) were planned and were not carried out.

## 7. Evaluation and Results

All headline numbers are on subjects that the model never saw in training. The forest and the
baseline are also evaluated with strict leave-one-subject-out (LOSO) folds; seen-subject accuracy
is not reported. Results are generated by `formcoach eval` into `reports/`, which the
tables below cite.

### 7.1 Gate

**Table 4.** Exercise-in-progress detection on RecoFit, 5 subject-grouped folds, 276,080 windows
(`reports/loso_{energy,rf}_active_recofit_5fold.md`, `reports/loso_cnn*_active_recofit.md`).
Active recall is the share of exercise windows detected; false-open rate is the share of idle
windows classified as exercise.

| Model | Accuracy | Macro-F1 | Lowest fold | Active recall | False-open rate |
|---|---|---|---|---|---|
| Energy threshold (baseline) | 0.688 | 0.668 | 0.640 | 0.504 | 0.168 |
| Random forest | 0.872 | 0.867 | 0.854 | 0.791 | 0.066 |
| CNN, float | 0.840 | 0.837 | 0.828 | 0.804 | 0.131 |
| CNN, int8 | 0.835 | 0.832 | 0.823 | 0.802 | 0.139 |

Both learned models beat the baseline by a wide margin: the threshold detects only half of the
exercise windows. The forest leads the CNN by three points of macro-F1, and the difference is
almost entirely in false openings (6.6% against 13%); the two detect about the same share of
exercise windows. For a gate these errors have different costs: a missed exercise window can lose a
repetition, while a false opening only wastes camera frames. On the error that matters more, the
deployable int8 CNN is level with the forest. Quantization costs 0.5 points. Under strict LOSO the
forest's result is essentially unchanged (macro-F1 0.869 over 94 folds; median fold 0.873, lowest 0.700), which
supports reading the five-fold numbers as representative.

### 7.2 Other datasets, exercise recognition and transfer

**Table 5.** Random forest on unseen subjects (`reports/loso_rf_*.md`, `reports/transfer_rf_*.md`).
The energy baseline scores 0.665 on RecoFit and 0.648 on MM-Fit for the gate task.

| Task | Train → test | Folds | Accuracy | Macro-F1 | Median / lowest fold |
|---|---|---|---|---|---|
| Gate | RecoFit | 94 | 0.873 | 0.869 | 0.873 / 0.700 |
| Gate | MM-Fit | 10 | 0.954 | 0.935 | 0.929 / 0.775 |
| Gate | RecGym | 10 | 0.872 | 0.868 | 0.872 / 0.813 |
| Gate | RecoFit → MM-Fit | 10 | 0.770 | 0.741 | 0.719 / 0.594 |
| Exercise (5 classes) | RecoFit | 94 | 0.951 | 0.797 | 0.614 / 0.265 |
| Exercise (5 classes) | MM-Fit | 10 | 0.970 | 0.950 | 0.861 / 0.599 |
| Exercise (3 classes) | RecGym | 10 | 0.908 | 0.793 | 0.790 / 0.738 |
| Exercise (5 classes) | RecoFit → MM-Fit | 10 | 0.600 | 0.333 | 0.248 / 0.147 |

Within a dataset the forest generalizes to new people on all three cohorts. Exercise recognition
on RecoFit is limited by the rarest class: recall is 0.83 for press and 0.81 for curl, but 0.36 for
lateral raise, which has only 23 minutes of data and is mostly absorbed into "other" (Figure 5).

Across datasets the picture changes. Trained on RecoFit and tested on MM-Fit, the gate drops from
0.935 to 0.741, and its false-open rate rises to 26%. Exercise recognition collapses to macro-F1
0.333, and 4 of 2,196 curl windows are recognized. The sensor moves from the right forearm to the
wrist and its orientation changes, and the features do not survive that. This is the most
important result for the project's next step, because our wearable is a third placement: models
trained on public data cannot be assumed to work on it. It is the reason the device model is
trained on RecoFit and MM-Fit together with rotation augmentation, and the reason the team
recordings exist.

![Figure 5](../../reports/figures/loso_rf_exercise_recofit_confusion.png)

**Figure 5.** Exercise recognition on RecoFit, random forest, pooled over 94 held-out subjects.

### 7.3 Repetition counting

**Table 6.** Repetition counting per exercise on MM-Fit, all 21 workouts and 10 subjects
(`reports/rules_validation.md`, `reports/baseline_repcount.md`). Error is the mean absolute
difference per set between the counted and the labelled repetitions; "exact" is the share of
sets counted exactly. The pose counter is scored once per set; the IMU baseline is scored on
each of the two watches, so it has twice as many set recordings.

| Exercise | Sets | Labelled repetitions | Found by pose | Pose error (exact) | IMU set recordings | IMU peak-detection error (exact) |
|---|---|---|---|---|---|---|
| Curl | 59 | 599 | 586 | 0.22 (92%) | 118 | 0.69 (50%) |
| Press | 60 | 598 | 540 | 0.97 (5%) | 120 | 3.66 (18%) |
| Raise | 56 | 559 | 557 | 0.04 (98%) | 112 | 1.87 (38%) |
| Squat | 64 | 639 | 637 | 0.03 (97%) | 128 | 3.71 (23%) |
| All four | 239 | 2,395 | 2,320 | | 478 | |

Pose-based counting is far more accurate than the IMU baseline, which over-counts slow exercises
with its default settings. Feedback is given per repetition, so this accuracy matters directly: a
missed or extra repetition attaches feedback to the wrong movement. The press is the weak case.
The pose counter finds 540 of 598 press repetitions and is exact on only 5% of sets, which means it
loses about one repetition in almost every set. The likely cause is that the adaptive thresholds
need the range of motion to build up before the first repetition counts, but this is not confirmed.
Fusion of IMU and pose has been run only on the 30-second demonstration session, where the IMU
counted 17, pose counted 10, and fusion returned the correct 10. Fusion was not evaluated on the
whole dataset. The press result is consistent with what Section 7.5 finds for gating: a counter
that starts at the edge of a set loses the first repetition.

### 7.4 Form rules

No dataset labels form faults for our exercises, so each rule is tested in two ways on the 2,320
MM-Fit repetitions of Table 6. Specificity is the pass rate on the repetitions as recorded.
MM-Fit does not say that its participants used correct form; we *treat* every recorded repetition
as correct, so a flagged repetition counts as a false alarm even though some of them may really
be poor form. Sensitivity is the detection rate after a synthetic fault is applied to the same
repetitions, for example scaling the range of motion by 0.7 or adding 25° of trunk lean. A
synthetic fault shows that a rule responds to that change in the angle series. It does not show
that the rule catches faults as people actually make them, and we regard it as limited evidence.

Thresholds are evaluated in three ways. *Design* thresholds are the values written from anatomy.
*Calibrated, same subjects* places each threshold at the 5th or 95th percentile of all MM-Fit
repetitions and judges those same repetitions, which is how the first draft's calibrated file was
made and which cannot fail on specificity by construction. *Calibrated, held-out subjects* is the
honest version: the ten subjects are split into five groups of two, each group is judged with
thresholds calibrated on the other eight, and the results are pooled. We call a rule *working*
when it passes at least 90% of unmodified repetitions and detects at least 90% of the injected
faults.

**Table 7.** Form rules on MM-Fit 3-D pose: pass rate on unmodified repetitions / detection rate
with the synthetic fault (`reports/rules_heldout.md`, from `formcoach eval rules-heldout`).

| Synthetic fault | Rule expected to fire | Repetitions | Design thresholds | Calibrated, same subjects | Calibrated, held-out subjects | Works held out |
|---|---|---|---|---|---|---|
| Curl, range × 0.7 | `CURL_PARTIAL_ROM` | 586 | 0.000 / 1.000 | 0.898 / 0.817 | 0.901 / 0.814 | no |
| Curl, elbow shifted | `CURL_SWING` | 586 | 1.000 / 1.000 | 0.922 / 1.000 | 0.911 / 1.000 | yes |
| Curl, speed × 2 | `CURL_TOO_FAST` | 586 | 0.642 / 1.000 | 0.949 / 0.985 | 0.939 / 0.978 | yes |
| Press, no lockout | `PRESS_NO_LOCKOUT` | 540 | 0.000 / 1.000 | 0.950 / 0.904 | 0.933 / 0.859 | no |
| Press, trunk lean 25° | `PRESS_TRUNK_LEAN` | 540 | 0.420 / 1.000 | 0.950 / 0.996 | 0.926 / 0.957 | yes |
| Raise, bent elbow | `RAISE_BENT_ELBOW` | 557 | 0.104 / 1.000 | 0.950 / 0.050 | 0.892 / 0.108 | no |
| Raise, partial | `RAISE_PARTIAL` | 557 | 1.000 / 0.363 | 0.950 / 1.000 | 0.910 / 1.000 | yes |
| Squat, shallow | `SQUAT_SHALLOW` | 637 | 0.463 / 0.936 | 0.900 / 0.834 | 0.845 / 0.837 | no |
| Squat, trunk lean 25° | `SQUAT_FORWARD_LEAN` | 637 | 1.000 / 0.192 | 0.950 / 0.994 | 0.920 / 0.987 | yes |
| Squat, knee valgus | `SQUAT_KNEE_VALGUS` | 637 | 0.931 / 0.557 | 0.947 / 0.432 | 0.937 / 0.529 | no |
| Squat, speed × 2 | `SQUAT_TOO_FAST` | 637 | 0.143 / 1.000 | 0.942 / 1.000 | 0.942 / 1.000 | yes |

With the design thresholds only `CURL_SWING` works. The design column shows two distinct
failures. Rules such as `CURL_PARTIAL_ROM` and `PRESS_NO_LOCKOUT` detect every synthetic fault only
because they fire on every repetition, faulty or not: their thresholds assume anatomical angles
that this pose source never reports. Rules such as `SQUAT_FORWARD_LEAN` never fire on normal
repetitions but miss most injected faults, so their thresholds are too loose.

Calibration fixes most of this, and it survives the separation of subjects: **6 of 11 rules work
on held-out subjects**, against 7 of 11 when the same subjects are used for calibration and
evaluation and 1 of 11 with the design values. The one rule that held-out evaluation removes is
`PRESS_NO_LOCKOUT`, whose detection falls from 0.904 to 0.859. Holding subjects out lowers the pass
rate of the calibrated rules a little, from 0.90 to 0.95 by construction to between 0.82 and
0.94 across all 16 rules, which is the size of the optimism in the same-subject numbers.

Five rules do not work on this pose source even after calibration, and they fail in different
ways. `CURL_PARTIAL_ROM` and `SQUAT_SHALLOW` are close (pass 0.85 to 0.90, detection 0.81 to
0.84): a 30% loss of range is not always enough to cross a threshold that must also tolerate
the natural spread between people. `SQUAT_KNEE_VALGUS` detects about half of the injected faults
under every threshold; knee tracking from a single frontal 3-D pose is too noisy for it.
`RAISE_BENT_ELBOW` cannot be calibrated at all: in MM-Fit pose a nominally straight arm at the
top of a raise already reads as bent, so the calibrated threshold moves from 140° to between 95°
and 112°, and the synthetic bent elbow no longer crosses it (detection 0.108).

The pooled numbers also hide a dependence on who the thresholds were calibrated on. In the
worst of the five folds the pass rate falls as low as 0.33 for `RAISE_BENT_ELBOW` and
`RAISE_TOO_FAST` and 0.42 for `PRESS_NO_LOCKOUT` (`reports/rules_heldout.md`, second table). The
folds are small, two subjects and as few as 186 repetitions, so these are noisy, but they mean
that a person whose movement differs from the calibration group can still be flagged on most
repetitions. Ten subjects are not enough to calibrate thresholds for people in general. The
engine itself behaves as intended; what does not transfer is the threshold, between pose sources
and to a lesser degree between people. The webcam thresholds rest on one person (Section 6.3)
and have no held-out evaluation at all.

### 7.5 Gated versus always-on vision

This is the test of the hypothesis. The first draft ran it on one 30-second clip; here it runs on
whole workouts, with exercise, rest and transitions, and with every learned gate judged on people
it never saw.

**Benchmark.** Each of the 21 MM-Fit workouts is cut into *exercise blocks*: the consecutive sets
of one of our four exercises together with the rest between them and half of the pause before
and after. This gives 81 blocks from all 10 subjects, 5.1 hours of left-watch IMU and 3-D pose,
with 239 labelled sets and 2,395 labelled repetitions. Only 28.3% of the frames lie inside a
labelled set; the rest is rest and transitions. Each block is replayed through the same pipeline
as the demonstration: once with every frame processed (always-on) and once per gate, where the
angle, counting and rule stages only see the frames the gate lets through. Every gated run is
then compared with the always-on run of the same block, repetition by repetition (two
repetitions match when they overlap by at least half of the shorter one).

The learned gates are held out. The ten subjects are dealt into five groups of two (the same
groups as in Section 7.4). For each group, a random forest and an int8 CNN are trained on
RecoFit plus the other eight MM-Fit subjects, with the recipes of Section 5, and gate only the
blocks of the two subjects they never saw. The int8 CNN is run exactly as the firmware runs it,
including the firmware's quantization of each input window. Two reference gates frame the
result: always-on, and an *ideal* gate that opens exactly during the labelled sets, which is the
fewest frames any gate could process. The model flashed on the wearables is listed for context
only, because it was trained on most of these subjects.

**Table 8.** Gated against always-on vision with the firmware's settings (the gate opens after two
consecutive active windows and closes after six seconds of idle windows), 81 blocks, 2,342
always-on repetitions inside labelled sets (`reports/gating_heldout.md`). "Count error" is the
mean absolute error per set against the labelled count. It is computed like Table 6 but is not
comparable with it: here the counter runs continuously over a whole block and a repetition
belongs to the set its midpoint falls in, while in Table 6 the counter starts fresh on each set.

| Gate | Subjects | Frames processed | Always-on repetitions reproduced | Missed (first of a set) | Same feedback on reproduced repetitions | Count error | Repetitions counted outside sets |
|---|---|---|---|---|---|---|---|
| Always-on (baseline) | | 100% | (reference) | | | 0.42 | 430 |
| Ideal gate (labelled sets) | | 28.2% | 96.2% | 88 (25) | 94.9% | 0.33 | 0 |
| Energy threshold | | 57.4% | 82.2% | 418 (90) | 96.9% | 1.98 | 261 |
| Random forest | held out | 35.7% | 83.9% | 378 (157) | 96.6% | 1.81 | 92 |
| CNN, int8 | held out | 54.6% | 93.6% | 151 (88) | 97.5% | 0.91 | 175 |
| CNN, int8, as flashed | seen | 47.6% | 93.5% | 152 (95) | 96.8% | 0.88 | 146 |

With the firmware's settings the hypothesis does not hold. The held-out CNN gate skips 45% of
the frames, but the gated system loses 151 of 2,342 repetitions (6.4%), and its count error
doubles from 0.42 to 0.91 repetitions per set. More than half of the lost repetitions (88) are
the first repetition of a set. The gate needs two windows of movement before it opens, and the
repetition counter then needs to see the range of the movement before it counts, so a set that
starts from rest loses its first repetition. The forest is the more selective gate (it processes
36% of the frames, close to the ideal 28%) but it opens later, a median of 1.9 s into a set, and
loses 16% of the repetitions. The energy threshold is worse on both axes. Where a repetition is
found by both runs, the feedback is the same in 97 to 98% of cases for every gate, so the damage
is almost entirely in missed repetitions, not in changed feedback.

Two further observations change how the baseline should be read. First, always-on vision is not
a gold standard: it counts 430 repetitions outside every labelled set, 16% of everything it
counts, while people pick up, put down and adjust the weights. Each of those would receive
feedback nobody asked for. Second, even the ideal gate loses 3.8% of always-on's repetitions,
because the counter loses the frames just before a set that let it settle. Both point to the
same remedy: the frames from just before the gate opened.

**A frame buffer.** We added one mechanism to the replay: the last few seconds of camera frames
are held in memory while the gate is closed, and when the gate opens they are processed first.
Each gate was run at twelve settings: opening after one or two active windows, closing after 6
or 20 seconds, and a buffer of 0, 2 or 4 seconds. All twelve are listed for every gate in
`reports/gating_heldout.md` and drawn in Figure 6. To avoid choosing the best-looking setting on
the test subjects, the setting is chosen per fold on the *other* eight subjects (the fewest
frames that keep at least 98% of always-on's repetitions) and then scored on the two held-out
subjects. The 98% target itself is our choice, and we made it after seeing the full table of
settings; the same procedure with targets of 95, 97 and 99% is reported next to it.

**Table 8b.** The same benchmark with each gate's setting chosen without the test subjects
(`reports/gating_heldout.md`, "Settings chosen without the test subjects"). "Exact sets" is the
share of labelled sets counted exactly.

| Gate | Subjects | Setting chosen | Frames processed | Repetitions reproduced | Missed (first of a set) | Same feedback | Count error | Exact sets | Outside sets |
|---|---|---|---|---|---|---|---|---|---|
| Always-on (baseline) | | | 100% | (reference) | | | 0.42 | 63.2% | 430 |
| Ideal gate | | 4 s buffer | 33.4% | 97.4% | 60 (0) | 98.2% | 0.36 | 72.8% | 16 |
| Energy threshold | | opens after 1 window, 20 s hold, 4 s buffer (4 of 5 folds) | 82.6% | 93.0% | 165 (22) | 99.4% | 1.05 | 54.4% | 363 |
| Random forest | held out | opens after 1 window, 20 s hold, 4 s buffer | 62.7% | 98.0% | 47 (23) | 97.6% | 0.51 | 64.0% | 264 |
| **CNN, int8** | **held out** | **firmware settings, 4 s buffer** | **63.5%** | **98.8%** | **28 (12)** | **98.3%** | **0.46** | **65.3%** | **224** |
| CNN, int8, as flashed | seen | firmware settings, 4 s buffer | 55.5% | 99.1% | 22 (8) | 98.0% | 0.44 | 66.5% | 193 |

![Figure 6](../../reports/figures/gating_heldout_tradeoff.png)

**Figure 6.** Frames processed against always-on repetitions reproduced, for every gate and
setting. Large markers are the firmware's settings; small markers are the other eleven settings
of the same gate. Up and to the left is better; the ideal gate marks the fewest frames possible.

With a four-second frame buffer and the firmware's own gate settings, the held-out int8 CNN gate
reproduces 98.8% of always-on's repetitions, gives the same feedback on 98.3% of them, and
processes 64% of the frames. Measured against the labelled counts it is as accurate as always-on
vision (0.46 against 0.42 repetitions per set; 65% against 63% of sets exact), it never misses a
whole set, and it counts about half as many repetitions outside the sets (224 against 430). The
selection procedure chose the firmware's opening and closing settings in every fold, so the
wearable needs no change; the buffer lives on the laptop. The result does not hinge on the 98%
target. With a target of 95 or 97% the same procedure settles on a two-second buffer (59 to 60%
of the frames, 97.3% of the repetitions); with 99% it keeps the four-second buffer and opens the
gate after one active window in four of the five folds (72% of the frames, 99.1% of the
repetitions).

**Table 8c.** The held-out int8 CNN gate per exercise: firmware settings / with the chosen frame
buffer (`reports/gating_heldout.md`).

| Exercise | Blocks | Always-on repetitions | Frames processed | Repetitions reproduced | Missed | Count error (always-on) |
|---|---|---|---|---|---|---|
| Curl | 21 | 574 | 53.0% / 62.4% | 90.6% / 98.6% | 54 / 8 | 1.25 / 0.51 (0.42) |
| Press | 20 | 609 | 53.2% / 61.1% | 97.2% / 99.5% | 17 / 3 | 0.55 / 0.65 (0.58) |
| Raise | 19 | 549 | 50.8% / 59.4% | 94.2% / 99.1% | 32 / 5 | 0.70 / 0.23 (0.21) |
| Squat | 21 | 610 | 63.5% / 73.7% | 92.1% / 98.0% | 48 / 12 | 1.11 / 0.45 (0.45) |

The buffer helps every exercise. The squat is the weakest case for a wrist sensor, as expected:
the wrist moves least, the gate opens latest (a median of 0.8 s into the set), and the gate
stays open for the largest share of frames.

**What this does and does not show.** The hypothesis as we wrote it, *the same* feedback at a
fraction of the frames, is not met exactly: the gated and always-on outputs are identical for
52% of the blocks, and 28 repetitions are still lost. What the evidence supports is a weaker and
more precise statement: on unseen subjects, a wrist gate with a short frame buffer reproduces
98.8% of always-on's repetitions with the same feedback on 98.3% of them, matches its counting
accuracy against ground truth, and gives less unrequested feedback during rest, while processing
64% of the frames. The saving is real but modest. An ideal gate would process 33%; the gap is
the CNN's false openings, which Table 4 already showed to be its weakness (it calls 13 to 17% of
the held-out idle windows active), and which a longer training run or the forest's features
could reduce.

The limits of this result are as follows. (1) The replay reads MM-Fit's stored 3-D pose and runs
no pose model, so it measures frames, not processor time. Frames are the cost that pose
estimation scales with; the per-frame cost on a laptop is measured separately (Section 7.6).
(2) It is ten subjects in one laboratory with a smartwatch on the left wrist, not our wearable.
(3) The frame buffer is evaluated in replay. The live application runs with a two-second
buffer, a length chosen on our own pilot takes and by eye on one laptop (no visible slowdown at
two seconds, visible stutter at four), and its cost there is not measured: in live use the
buffered frames must be processed after the gate opens, which delays the feedback on the first
repetition of a set by the time that takes, and two seconds of frames are held in memory while
the gate is closed. (4) Twelve settings and a 98% target are our
choices, and the target was chosen after the settings had been compared; every setting and three
other targets are reported. The choice of setting is also not fully blind to the test subjects:
the blocks used to choose it are gated by models whose training data included the test
subjects, although no test block takes part in the choice.
(5) The first draft's single-clip result (Table 8 there) is withdrawn: that clip's IMU stream had
not been resampled to 50 Hz, so the model gate was given windows of about one second instead of
two.

### 7.6 On-device and live operation

**Table 9.** The int8 gate on the wearable (`reports/gate_cnn_export.md`, `reports/device.md`,
self-test logs in `reports/logs/`).

| Measure | Value |
|---|---|
| Parameters | 6,390 |
| Model size (TensorFlow Lite, int8) | 16,760 bytes |
| Working memory (tensor arena) | 6,196 bytes of a 40 KB budget |
| Inference time, median / 95th percentile | 13.40 ms / 13.47 ms |
| Firmware image | 643,792 bytes |
| Sample rate and drops over USB serial | 50.0 Hz, 0 dropped |
| Battery life | more than 30 minutes of active use on one charge (one unit, not run to empty) |
| Pose estimation on the laptop: time per frame; processor load with and without pose | [TBD: `reports/pose_cost.md`] |
| Feedback latency, repetition end to cue on screen (target under 500 ms) | [TBD: `reports/latency.md`] |

The model fits with a wide margin: it uses about 15% of its memory budget, and one inference every 0.5
seconds occupies the processor for under 3% of the time. Four wearables have been assembled and
flashed. In their self-tests all four detect the IMU, stream at 50 Hz without drops, read gravity
within 5% of 1 g, and run inference in 13.4 ms; two have a push button that does not register. The
live application runs MediaPipe Lite on a webcam at about 30 frames per second on one team
member's laptop, counting and judging each arm separately. The end-to-end path, with the
wearable's gate deciding over Bluetooth when the laptop runs pose estimation, ran with a real
unit on 2026-11-18.

Section 7.5 measures gating in frames. To turn frames into processor time we measure, on the
laptop with its webcam, the load of reading the camera alone and of running MediaPipe on every
frame; a gate that processes a fraction *f* of the frames then costs about
idle + *f* × (pose − idle). [TBD: with the measured values and *f* = 0.64, state the saving.]

### 7.7 Transfer to our own sensor

This section is a pilot with one person and one wearable (Section 2), and its results are
preliminary by design.

**Table 10.** Gates trained on public data, on our own sensor: share of exercise windows detected
and share of idle windows called active, for the energy threshold, the forest and the int8 CNN,
and how often the gate state computed on the wearable agrees with the same model run on the
laptop [TBD: `reports/transfer.md`]. The labels come from the camera (a stretch counts as
exercise where always-on vision counted repetitions), not from a person marking the recording.

**Table 10b.** Gated against always-on vision on our own takes, with the gate state the wearable
sent, without a frame buffer (as the takes were recorded), with the 2 s buffer the live
application now starts with and with the 4 s buffer of Section 7.5: frames processed, repetitions reproduced, missed and extra, same feedback
[TBD: `reports/gating_pilot.md`, "All sessions together"].

## 8. Discussion, Applications and Limitations

**What the results mean.** Three of the four supporting objectives have evidence behind them. A
learned gate clearly beats an energy threshold on unseen people, and the version small enough for
a microcontroller gives up three points of macro-F1 to a random forest only through extra false
openings, which waste frames but do not lose repetitions. That network fits and runs on a wearable
that costs about $16 in parts. Pose-based segmentation counts repetitions accurately for three of
four exercises. The fourth objective, valid form rules, is not yet met: the engine works, but
thresholds must be calibrated for each pose source, and a webcam is a different source from the
dataset used for calibration.

The hypothesis is answered more precisely than "yes" or "no". On whole workouts and unseen
subjects, the gate as deployed does not give the same feedback as always-on vision: it loses 6%
of the repetitions, most of them the first of a set. The loss is not mainly the gate's
classification error. Even a perfect gate loses repetitions, because a counter that starts from
nothing at the moment the gate opens has missed the start of the movement. Keeping the last four
seconds of frames and processing them when the gate opens removes most of the loss: 98.8% of
the repetitions are reproduced, with the same feedback on 98.3% of them, at 64% of the frames.
The result also corrects an assumption in the hypothesis. Always-on vision is not the ideal to
be matched: it produces about 16% of its repetitions during rest, and gating removes about half of
those. The practical consequences are that a gated system needs a frame buffer, that the gate
should be tuned for recall, and that the remaining cost is false openings, where the int8 CNN
is weaker than the forest.

**Trade-offs.** The forest is the more accurate gate but depends on 63 floating-point features
that the firmware does not compute; the CNN is less accurate but deployable. Rules are transparent
and need no fault labels, but each threshold is a claim about a particular pose model and camera.
Evaluating on public data made every number reproducible without hardware, at the price that none
of it yet describes our own sensor.

**Applications.** Beyond home fitness, the same design could track range of motion and tempo
between physical-therapy visits. More generally it is a pattern for edge AI: a cheap always-on
sensor gates an expensive model to save energy and limit recording, as in smart cameras or
wildlife and industrial monitoring.

**Limitations.** Only 10 subjects have pose data. Public subjects are probably younger and fitter
than the general population. The public sensors sit on the forearm or a smartwatch, not on our
device, and the transfer result in Section 7.2 shows how much that can matter. There are no real
form-fault labels: rule sensitivity is measured with synthetic perturbations, which may not
resemble real faulty movement, and "correct form" is assumed for all MM-Fit repetitions. The pose
is from a single frontal camera. The gating benchmark measures frames on stored pose, not
processor time, and its frame buffer runs in the live application at a length whose cost there
is not measured. Our own sensor is
covered by a pilot with one person who is also a developer. Hardware reliability across kits is still uneven. The system
covers four exercises with hand-written rules.

**Ethics and privacy.** Gating reduces the time the camera is on. Team video stays on each owner's
machine, subjects are coded, and no personal data is published. FormCoach is a training aid, not a
medical device. Incorrect feedback could encourage a wrong movement, so coaching messages are
conservative and every threshold is documented. The wearable contains a lithium-polymer cell, and
its handling rules are part of every hardware document. All datasets are used under their licenses
and cited.

## 9. Conclusion and Future Work

Unsupervised strength training lacks form feedback, and always-on vision is a costly way to
provide it. We built a system in which a wrist sensor decides when the camera looks: a pipeline
that turns three public datasets into about 600,000 labelled windows, a gate model in three
variants, a pose and rules pipeline, firmware, and an evaluation harness that regenerates every
table. On unseen subjects the learned gate reaches macro-F1 0.83 to 0.87 against 0.67 for an energy
threshold, and the deployable version runs in 13.4 ms on the microcontroller. Pose-based counting
is accurate for three of four exercises. On whole workouts and unseen subjects, the gated system
with a four-second frame buffer reproduced 98.8% of always-on's repetitions with the same
feedback on 98.3% of them while processing 64% of the frames, and without the buffer it lost 6%
of the repetitions. Six of eleven form rules work on subjects held out of their calibration. The
main limitations are that models did not transfer between sensor placements, that rule
thresholds did not transfer between pose sources, that the frame buffer is evaluated in replay
and not yet measured in the live application, and that our own sensor has only a one-person
pilot behind it. The contribution is an
open, reproducible reference design for sensor-gated form feedback: hardware, firmware, data
pipeline, models and evaluation.

Possible extensions beyond this project include a learned per-repetition fault classifier if a
labelled dataset becomes available, personalization by fine-tuning the last layer on a few of a
user's repetitions, more exercises and a second camera view, coaching sentences generated from
fault codes by a local language model, and clinical range-of-motion targets for physical therapy.

## 10. Team Contributions

- **Robert Ashe (group leader):** system architecture and repository; data acquisition and
  processing pipeline; baselines, CNN gate and int8 export; rules engine and evaluation harness;
  firmware and first-board bring-up; assembly and self-test of the wearables; browser Bluetooth
  viewer; recording protocol; report outline and this draft.
- **Christian Byars:** live webcam application (per-arm counting, overlay, wearable link, session
  logging); first MediaPipe runs and the fix for Apple-silicon laptops; labelled webcam test sets
  and the provisional webcam curl thresholds.
- **Ruby Rios Ramirez:** form-feedback rules and the exercise and health perspective behind them
  (which faults matter and how the coaching messages are worded); revision and submission of the
  report outline.
- **Bryce Hall:** project scoping and the pitch presentation; took part in the wearable build and
  bench-testing sessions; review and editing of the outline and report draft.
- **Rochelle Reyes:** project scoping and the pitch presentation; took part in the wearable build
  and bench-testing sessions; review of the outline and of the pose and form-feedback sections.

### Author biographies

[TODO: one paragraph per co-author, written by that person (program, background, role in the
project, interests). Required for the final report.]

- **Robert Ashe.** [TODO]
- **Christian Byars.** [TODO]
- **Ruby Rios Ramirez.** [TODO]
- **Bryce Hall.** [TODO]
- **Rochelle Reyes.** [TODO]

## 11. References

Bazarevsky, V., Grishchenko, I., Raveendran, K., Zhu, T., Zhang, F., & Grundmann, M. (2020).
*BlazePose: On-device real-time body pose tracking* (arXiv:2006.10204). arXiv.
https://doi.org/10.48550/arXiv.2006.10204

Bian, S., & Lukowicz, P. (2025). *RecGym: Gym workouts recognition dataset with IMU and
capacitive sensor* [Data set]. UCI Machine Learning Repository. https://doi.org/10.24432/C5PW4K

Bian, S., Rey, V. F., Yuan, S., & Lukowicz, P. (2022). *The contribution of human body
capacitance/body-area electric field to individual and collaborative activity recognition*
(arXiv:2210.14794). arXiv. https://doi.org/10.48550/arXiv.2210.14794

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

Ordóñez, F. J., & Roggen, D. (2016). Deep convolutional and LSTM recurrent neural networks for
multimodal wearable activity recognition. *Sensors, 16*(1), 115.
https://doi.org/10.3390/s16010115

Parmar, P., Gharat, A., & Rhodin, H. (2022). Domain knowledge-informed self-supervised
representations for workout form assessment. In *Computer Vision – ECCV 2022* (pp. 105–123).
Springer. https://doi.org/10.1007/978-3-031-19839-7_7

Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., … Duchesnay,
É. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research,
12*, 2825–2830.

Strömbäck, D., Huang, S., & Radu, V. (2020). MM-Fit: Multimodal deep learning for automatic
exercise logging across sensing devices. *Proceedings of the ACM on Interactive, Mobile,
Wearable and Ubiquitous Technologies, 4*(4), 1–22. https://doi.org/10.1145/3432701

Wang, J., Chen, Y., Hao, S., Peng, X., & Hu, L. (2019). Deep learning for sensor-based activity
recognition: A survey. *Pattern Recognition Letters, 119*, 3–11.
https://doi.org/10.1016/j.patrec.2018.02.010

[TODO: add software documentation for MediaPipe Pose Landmarker, TensorFlow Lite for
Microcontrollers, the Seeed Studio XIAO ESP32-S3 and the Bosch BMI160 datasheet.]

## 12. Appendix and Reproducibility

**Repository.** https://github.com/nthPerson/BDA696_Group_Project (public) holds all code,
firmware and documentation. It contains no raw datasets (fetched by script, for license and size
reasons), no team video, and no credentials or keys.

**Reproducing the results.** From a fresh clone: `make setup` (locked environment), `make data`
(download and checksum), `make features`, `make train-gate`, `make eval` (regenerates every table
and figure under `reports/`), and `make demo` (the full pipeline on a recorded public session, no
hardware). Each report records the command, code commit and seed that produced it.

**Where to find details.** Table 11 maps the paper to the repository.

**Table 11.** Supporting material in the repository.

| Material | Location |
|---|---|
| Result tables and figures, including per-fold tables | `reports/`, `reports/figures/` |
| Device self-test logs | `reports/logs/` |
| System design specification | `docs/02-system-design.md` |
| Dataset notes and data manifest | `docs/04-datasets.md`, `data/MANIFEST.md` |
| Design decisions, numbered | `docs/DECISIONS.md` |
| How-to guides per component | `docs/howto/` |
| Rule definitions and thresholds | `src/formcoach/rules/*.yaml` |
| Model and preprocessing constants on the device | `firmware/model/` |
| Hardware: parts, wiring, flashing, battery safety | `docs/03-hardware.md`, `docs/assembly-day.md` |
