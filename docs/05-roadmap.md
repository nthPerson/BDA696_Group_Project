# 05 — Roadmap, milestones, roles, definition of done

Working weeks run late September → early December 2026. Robert confirmed the last three due dates on 2026-12-02: slides Dec 7, presentation Dec 9, report Dec 11.

## 1. Course deliverables

| Deliverable | Due (fill in) | Produced from |
|---|---|---|
| Pitch Presentation | done (late Sep) | `docs/pitch/` (slides + PDF, archived) |
| Written Report Outline | 2026-10-28 (Canvas PDF, group leader submits) | `reports/` baseline tables + `docs/report/outline.md` |
| First Draft | ____ (drafted 2026-11-12; `[TODO]`/`[TBD]` items open) | `docs/report/draft-short.md` (submitted version) cut from `docs/report/draft.md` (full) + `reports/` |
| Final Presentation Slides | 2026-12-07 (Canvas PDF, group leader submits) | `docs/slides/outline.md` (plan and content) → deck in `docs/slides/` |
| Final Written Report | 2026-12-11 | `docs/report/final.md` (+ export to .docx/.pdf) |
| Final Presentation | 2026-12-09 (15 min: 12 min slides + 3 min live demo on the Bench coach page) | slides + live demo |

## 2. Phases

### Phase 1 — Data, baselines, pose PoC (Sep 23 – Oct 6)

- [x] Repo skeleton, CI, README quickstart (Checkpoint 0)
- [x] MM-Fit, RecoFit, RecGym fetch + loaders + profile report (Checkpoint 1)
- [x] Signal pipeline, windows/features, LOSO utility, RF baseline, peak-count baseline (Checkpoint 2)
- [x] Pose extraction, angle module, rep segmentation, replay demo (Checkpoint 3)
- [x] Parts ordered and received (2026-09-27) · [ ] case v1 modeled and test-printed (Robert)
- [x] PlatformIO project compiles in CI (no hardware needed)
- [x] `docs/report/outline.md` drafted from the profile + baseline reports (2026-10-14; team fills `[TODO]`s, export to PDF) → **Written Report Outline**

### Phase 2 — Build, firmware, gate on device, rules v1 (Oct 7 – Oct 27)

- [ ] Build session: 5 + 1 units assembled, flashed, registered in `docs/devices.md`; wiring guide with photos
- [~] Firmware v1.1 written, compiles in CI, not yet flashed; `record --source serial|ble` written, untested on hardware; `demo --source ble` not wired (see `docs/assembly-day.md`)
- [~] Keras 1D-CNN gate trained on RecoFit + MM-Fit; LOSO vs RF; int8 export; in the firmware build · [ ] deployed; on-device latency/RAM/flash measured (Checkpoint 5)
- [x] `rules.yaml` v1 for four exercises; rules unit tests; `eval rules` on MM-Fit; thresholds calibrated and judged on held-out subjects (`eval rules-heldout`, ADR-0042)
- [ ] End-to-end demo: wearable → gate → pose → rules → overlay + LED; 30-second demo video (not made yet). Progress: first run with a real kit, `demo --camera 0 --board ble` on Windows, 2026-11-18; the FormCoach Bench coach page (`docs/howto/bench.md`) is built but not yet hardware-verified
- [~] `docs/report/draft.md` written 2026-11-12 from the outline and `reports/`; team fills the `[TODO]`s, `[TBD]` measurements still to run → **First Draft**

### Phase 3 — Validation, ablations, benchmark, freeze (Oct 28 – Nov 17)

- [ ] Team validation recordings: reduced to a one-person pilot (`docs/howto/pilot-recording.md`, 2026-12-04; not yet recorded). `eval transfer` built and tested on synthetic takes (ADR-0043); it needs the pilot takes
- [x] Gated vs always-on on whole MM-Fit workouts with held-out subjects: `eval gating-heldout` → `reports/gating_heldout.md` (2026-12-04, ADR-0041) · [ ] device gate on our own takes (`eval gating --gate device`, needs the pilot)
- [ ] `eval pose-ablation` (Lite / Full / Heavy; YOLO11n-pose optional)
- [~] `eval latency` and `eval pose-cost` built (ADR-0043), tables need the pilot takes and one run on the laptop; `eval device` done; battery test (battery: K5 ran > 30 min of active use on one charge, 2026-12-01, a lower bound, not run to empty)
- [x] **Go/no-go on the vision path (~Nov 3)**: **go**, recorded late on 2026-12-04 (ADR-0040); the fallback in `docs/02-system-design.md` §9 is not built
- [ ] Feature freeze ~Nov 10; `make eval` regenerates every table and figure
- [ ] Streamlit session dashboard v1: superseded by the Bench's review page (ADR-0035); not started. Dockerfile for the replay path
- [~] `docs/slides/outline.md` written 2026-12-04 (plan, slide content, demo script; four PENDING items); deck not built yet → **Final Presentation Slides**

### Phase 4 — Report, video, presentation (Nov 18 – Dec 9)

- [ ] Final report with all results produced by scripts; error analysis; limitations; reproducibility appendix
- [ ] live-demo failure rehearsal (BLE drop → serial; camera missing → replay)
- [ ] README followed by a teammate from a fresh clone (recorded as a test)
- [ ] Anonymized team validation set archived with manifest
- [ ] **Final Written Report** and **Final Presentation**

## 3. Roles (provisional; build so anyone can run anything)

| Member | Owns | First tasks |
|---|---|---|
| Robert Ashe (lead) | Hardware, firmware, case, architecture, GitHub | Order parts, case v1, firmware v0, build session |
| Ruby Rios Ramirez | Data engineering | Loaders, profile report, Parquet store, manifest |
| Rochelle Reyes | Vision & rules | Pose extraction, angles, rep segmentation, `rules.yaml` |
| Christian Byars | Embedded ML & evaluation | RF baseline, CNN gate, quantization, LOSO + gating harness |
| Bryce Hall | Application, docs & demo | Overlay app, dashboard, README, report assembly, slides, video |

When you (Claude Code) do a teammate's task because they are unavailable, write it so they can take it over: docstrings, a `docs/howto/<topic>.md`, and a STATUS entry naming what they should read.

## 4. Stretch goals (off-limits until feature freeze)

1. Coaching sentences from fault codes via a local LLM (Ollama) or an API key Robert provides; suggest an easier regression exercise.
2. Learned per-rep fault classifier (only if Fitness-AQA access is granted).
3. Personalization experiment: last-layer fine-tuning on one subject's reps.
4. Physical-therapy framing (shoulder range-of-motion tracking).
5. Second camera / side-view robustness.

## 5. Definition of done

- `git clone && make setup && make demo` runs the replay pipeline on public data on Linux, macOS and Windows, and a teammate has confirmed it.
- Five wearables run the same firmware version, stream over BLE, and are registered in `docs/devices.md`; wiring guide and printable case files are in the repo.
- `make eval` regenerates every table and figure used in the report: LOSO results for baseline/RF/CNN/int8, cross-dataset test, rep-count MAE, rule validation, gated-vs-always-on efficiency, pose ablation, latency, on-device metrics, sensor transfer.
- `docs/STATUS.md` and `docs/DECISIONS.md` tell the story of how the project got here.
- Final report, slides and demo video are in `docs/`, and every number in them traces to a script.
