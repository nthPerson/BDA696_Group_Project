# FormCoach

Sensor-gated webcam form coaching. A wrist wearable the team builds (Seeed XIAO ESP32-S3 +
BMI160 IMU) runs a tiny int8 neural network that says "exercise in progress" over Bluetooth. A
Python app on a laptop uses that as a *gate*: only while the gate is open does it run MediaPipe
pose estimation on the webcam, segment reps and apply biomechanical rules to flag form faults on
four dumbbell exercises (bicep curl, overhead press, lateral raise, squat).

**Claim under test:** gated vision gives the same per-rep feedback as always-on vision while
processing a fraction of the frames on an ordinary laptop CPU.

BDA 696 group project, SDSU, Fall 2026. Team: Robert Ashe (lead), Ruby Rios Ramirez,
Rochelle Reyes, Christian Byars, Bryce Hall.

## Quickstart (5 minutes, no hardware needed)

Prerequisites: [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/).
`uv` downloads the right Python (3.11) for you; you do not need Python installed.

### Linux / macOS

```bash
git clone https://github.com/nthPerson/BDA696_Group_Project.git formcoach
cd formcoach
make setup     # creates .venv, installs the package + dev tools, installs git hooks
make demo      # runs the replay pipeline on public data (no wearable, no webcam)
```

### Windows

Use **Git Bash** (comes with Git for Windows) or PowerShell. `make` is not installed by default
on Windows; either install it once (`winget install ezwinports.make`) and use the commands above
in Git Bash, or run the equivalent `uv` commands directly:

```powershell
git clone https://github.com/nthPerson/BDA696_Group_Project.git formcoach
cd formcoach
uv sync --group dev              # = make setup
uv run pre-commit install
uv run formcoach demo --source replay   # = make demo
```

Serial ports on Windows are `COM3`, `COM5`, ... (Device Manager → Ports). On Linux they are
`/dev/ttyACM0` (add yourself to the `dialout` group), on macOS `/dev/cu.usbmodem*`.

> **Current state (2026-09-27):** Checkpoints 1–3 and the software halves of 4–6 are built:
> data → windows → LOSO baselines, the replay demo with pose rep segmentation, firmware v1.1
> (compiles in CI, not yet flashed), rules v1 + `eval rules`/`eval gating`, and the int8 CNN gate.
> What still needs a board is listed in the top entry of `docs/STATUS.md`.

## Everyday commands

| `make` target | Direct equivalent | What it does |
|---|---|---|
| `make setup` | `uv sync --group dev` | install everything needed for the replay pipeline |
| `make setup-all` | `uv sync --all-extras --group dev` | + MediaPipe/OpenCV, BLE/serial, TensorFlow/PyTorch, Streamlit |
| `make lint` / `make format` | `uv run ruff check .` / `uv run ruff format .` | lint and format (CI runs lint) |
| `make test` | `uv run pytest` | unit + integration tests |
| `make data DATASET=mmfit` | `uv run formcoach data fetch --dataset mmfit` | download + verify a dataset (resumable) |
| `make convert` | `uv run formcoach data convert` | raw downloads → IMUStream Parquet under `data/processed/` |
| `make profile` | `uv run formcoach data profile` | write `reports/data_profile.md` |
| `make features` | `uv run formcoach features build` | windows + features → `data/processed/` |
| `make train-gate MODEL=rf\|cnn` | `uv run formcoach train gate --model cnn` | RF laptop gate, or the CNN + int8 export into `firmware/model/` (needs `--extra train`) |
| `make eval` | `uv run formcoach eval all` | regenerate every table/figure in `reports/` (`--quick` for 10-fold RecoFit) |
| `make demo` | `uv run formcoach demo --source replay --headless` | the demo of record on the 30 s MM-Fit fixture (`--gate energy`, `--rules <yaml>`) |
| `make setup-live` | `uv sync --group dev --extra vision --extra device --extra bench` + fetch the pose model | one-time setup for live webcam coaching and the Bench |
| `make live CAMERA=1` | `uv run formcoach demo --camera 1` | live webcam coaching: skeleton, per-arm rep counts, coaching banner (`BOARD=ble` adds the wearable); see `docs/howto/live-demo.md` |
| `make bench ARGS="--camera 0"` | `uv run formcoach bench --camera 0` | FormCoach Bench: lab console (watch, signals, tuning, capture of team takes) and coach page in the browser; `--fake` needs no hardware; not yet run on real hardware (`docs/howto/bench.md`) |
| `make ble-viewer` | `uv run formcoach viewer` | live view of a kit over Bluetooth in Chrome/Edge (`--port`, `--no-open`); hosted at https://nthperson.github.io/BDA696_Group_Project/ble-viewer/ (`docs/howto/ble-viewer.md`) |
| `make record PORT=COM5` | `uv run formcoach record --source serial --port COM5` | record a team session (`--source fake` for a dry run without a board) |
| `make session-check DIR=…` | `uv run formcoach session check <dir>` | drops, gate timeline, reps vs expected |
| `make fw-build` | `uvx platformio run -d firmware` | compile the wearable firmware (`fw-upload PORT=COM5`, `fw-monitor PORT=COM5`, `fw-libtest`) |

`uv run formcoach --help` lists every command. Optional extras install with
`uv sync --extra vision` (webcam + pose), `--extra device` (BLE/serial), `--extra train`
(Keras/PyTorch, CPU wheels; `--extra train-gpu` adds the CUDA libraries on Linux), `--extra app`
(dashboard), `--extra bench` (the Bench's web server). Evaluation commands: `eval loso`,
`eval repcount`, `eval rules`, `eval rules-heldout`, `eval gating`, `eval gating-heldout`
(the main-claim benchmark, `docs/howto/gating.md`), `eval device`, and on the team's own takes
`eval latency`, `eval transfer`, `eval pose-cost` (`docs/howto/pilot-recording.md`).

## Repository map

```
CLAUDE.md            agent + contributor working rules (read this first)
.claude/             Claude Code hooks, skills and subagents shared by the team (docs/howto/claude-code-config.md)
docs/                00-START-HERE … 05-roadmap, STATUS.md (what's happening), DECISIONS.md (why)
src/formcoach/       the Python package: data/ signal/ pose/ rules/ models/ io/ app/ eval/ cli.py
firmware/            PlatformIO project for the wearable; include/protocol.h is the BLE contract
tests/               pytest suite (CI runs it on Linux, macOS and Windows)
data/                MANIFEST.md + fixtures/ are committed; external/ processed/ team/ are not
reports/             tables and figures regenerated by `make eval`
case/                Fusion 360 / STEP / STL for the 3D-printed case
notebooks/           exploration only; nothing production lives here
```

## Working agreements

- One task → one branch → one pull request with a description a teammate can follow.
  Conventional commit prefixes: `feat:`, `fix:`, `data:`, `docs:`, `fw:`, `chore:`, `test:`.
- `make lint test` must pass before merge; `main` is never broken. Pre-commit hooks enforce
  formatting locally. Direct commits to `main` are allowed (ADR-0048).
- Raw datasets and team recordings are **never committed**. `data/MANIFEST.md` records every
  file's source, SHA-256 and license. No video of a teammate is ever pushed anywhere.
- After a work session, add an entry to `docs/STATUS.md`; when you choose between alternatives,
  add a paragraph to `docs/DECISIONS.md`.
- Hardware: read the **battery safety** section of `docs/03-hardware.md` before touching a
  LiPo cell. Protected cells only, charge attended, never bypass the protection circuit.

## Documentation

| Read | For |
|---|---|
| `docs/00-START-HERE.md` | the checkpoint plan (what to build, in what order) |
| `docs/01-project-brief.md` | course context, deliverables, grading, success criteria |
| `docs/02-system-design.md` | firmware, BLE protocol, pipeline, schema, model, rules, evaluation |
| `docs/03-hardware.md` | BOM, wiring, flashing, case, **LiPo safety** |
| `docs/assembly-day.md` | build-session runbook: wiring tables, per-kit flash/test procedure, checklists |
| `docs/04-datasets.md` | MM-Fit, RecoFit, RecGym: formats, splits, licenses, known issues |
| `docs/05-roadmap.md` | phases, milestones, roles, definition of done |
| `docs/STATUS.md` | latest state, next steps, open questions, blockers |
| `docs/DECISIONS.md` | architecture decision records |
| `docs/howto/` | hand-over guides for work done on a teammate's behalf |

## Datasets and citations

MM-Fit (Strömbäck, Huang & Radu, IMWUT 2020), RecoFit (Morris et al., CHI 2014) and RecGym
(UCI 1128). Full citations and licenses are in `data/MANIFEST.md`.
