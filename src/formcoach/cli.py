"""``formcoach`` command-line entry point (typer).

Every Makefile workflow target maps to one command here so teammates without ``make``
(plain PowerShell on Windows) can run the same thing with ``uv run formcoach ...``.

Commands that are not implemented yet are *stubs*: they print exactly what they will do and
which checkpoint in docs/00-START-HERE.md delivers them, then exit 0. Replace the stub body,
keep the signature, add a test.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape

from formcoach import __version__
from formcoach.bench import DEFAULT_HTTP_PORT, VIDEO_WIDTH

console = Console(soft_wrap=True)  # no hard wrapping: output is parsed by tests and logs
app = typer.Typer(
    name="formcoach",
    help="Sensor-gated webcam form coaching (BDA 696, SDSU Fall 2026).",
    no_args_is_help=True,
    rich_markup_mode="markdown",
)
data_app = typer.Typer(help="Fetch, verify and profile datasets.", no_args_is_help=True)
features_app = typer.Typer(help="Build IMU windows and features.", no_args_is_help=True)
pose_app = typer.Typer(help="Pose extraction from video.", no_args_is_help=True)
train_app = typer.Typer(help="Train and export models.", no_args_is_help=True)
eval_app = typer.Typer(help="Evaluation harness (writes reports/).", no_args_is_help=True)
session_app = typer.Typer(help="Inspect recorded sessions.", no_args_is_help=True)
device_app = typer.Typer(help="Talk to a wearable over USB serial.", no_args_is_help=True)
app.add_typer(data_app, name="data")
app.add_typer(features_app, name="features")
app.add_typer(pose_app, name="pose")
app.add_typer(train_app, name="train")
app.add_typer(eval_app, name="eval")
app.add_typer(session_app, name="session")
app.add_typer(device_app, name="device")


def stub(command: str, checkpoint: int, what: str) -> None:
    """Print a clearly-labelled not-implemented notice and return (exit code 0)."""
    console.print(f"[bold yellow]STUB[/] [cyan]{command}[/] (Checkpoint {checkpoint})")
    console.print(f"  Will: {what}")
    console.print("  See docs/00-START-HERE.md and docs/STATUS.md for progress.")


class Dataset(StrEnum):
    mmfit = "mmfit"
    recofit = "recofit"
    recgym = "recgym"


class Source(StrEnum):
    replay = "replay"
    serial = "serial"
    ble = "ble"
    fake = "fake"  # software wearable for dry runs and tests (io/fake.py)


class Board(StrEnum):
    ble = "ble"
    serial = "serial"


class Gate(StrEnum):
    always_on = "always_on"
    energy = "energy"
    laptop = "laptop"
    device = "device"
    cnn = "cnn"  # the firmware's int8 model run on the laptop (needs the train extra)


class ReplayGate(StrEnum):
    """``demo``'s gates: those of :class:`Gate`, plus ``recorded`` (a Bench take's own gate,
    frame by frame)."""

    always_on = "always_on"
    energy = "energy"
    laptop = "laptop"
    device = "device"
    cnn = "cnn"
    recorded = "recorded"


def _version(value: bool) -> None:
    if value:
        console.print(f"formcoach {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")
    ] = False,
) -> None:
    """FormCoach CLI."""


# ---- data ------------------------------------------------------------------------------------
@data_app.command("fetch")
def data_fetch(
    dataset: Annotated[Dataset, typer.Option(help="Which public dataset to download.")],
    with_video: Annotated[
        bool, typer.Option(help="MM-Fit only: also download RGB video for --session workouts.")
    ] = False,
    session: Annotated[
        list[str] | None, typer.Option(help="MM-Fit workout ids for --with-video, e.g. w00.")
    ] = None,
    root: Annotated[
        Path | None, typer.Option(help="Download root (default: data/external).")
    ] = None,
    verify_only: Annotated[
        bool, typer.Option(help="Only check files already on disk; never download.")
    ] = False,
    by: Annotated[
        str | None, typer.Option(help="Name written to the manifest 'By' column.")
    ] = None,
) -> None:
    """Download a dataset into data/external/<name>/, verify SHA-256, update MANIFEST.md.

    Resumable: interrupted downloads continue from the `.partial` file. Files that do not match
    the registry are reported, never deleted (rule 7). See docs/howto/datasets.md.
    """
    from formcoach.data import fetch

    manifest_path = fetch.default_manifest_path() if root is None else None
    try:
        results = fetch.fetch_dataset(
            dataset.value,
            root,
            with_video=with_video,
            sessions=session or ["w00"],
            manifest_path=manifest_path,
            by=by,
            verify_only=verify_only,
        )
    except fetch.IntegrityError as exc:
        console.print(f"[bold red]integrity error:[/] {exc}")
        raise typer.Exit(2) from exc
    missing = 0
    for r in results:
        colour = {"downloaded": "green", "verified": "cyan", "missing": "red"}[r.status]
        extra = " (extracted)" if r.extracted else ""
        console.print(f"[{colour}]{r.status:10s}[/] {r.path}{extra}")
        missing += r.status == "missing"
    if manifest_path is not None:
        console.print(f"manifest: {manifest_path}")
    if missing:
        console.print(
            f"[yellow]{missing} file(s) missing; run without --verify-only to download.[/]"
        )
        raise typer.Exit(1)


@data_app.command("convert")
def data_convert(
    dataset: Annotated[
        Dataset | None, typer.Option(help="Convert one dataset (default: all present).")
    ] = None,
    force: Annotated[bool, typer.Option(help="Rewrite existing Parquet files.")] = False,
) -> None:
    """Convert raw downloads into IMUStream Parquet under data/processed/<dataset>/streams/."""
    from formcoach.data import convert, loader

    names = [dataset.value] if dataset else [n for n in ("mmfit", "recofit", "recgym")]
    for name in names:
        mod = loader(name)
        if not mod.available(mod.DEFAULT_ROOT):
            console.print(f"[yellow]{name}: raw data not found, skipped (run `make data`)[/]")
            continue
        written = convert.convert_dataset(name, None, force=force)
        console.print(f"[green]{name}[/]: {len(written)} stream file(s) written")
    console.print(f"streams: {len(convert.list_streams())} under {convert.PROCESSED_ROOT}")


@data_app.command("profile")
def data_profile(
    dataset: Annotated[
        Dataset | None, typer.Option(help="Profile one dataset (default: all present).")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Report path (default reports/data_profile.md)")
    ] = None,
) -> None:
    """Write reports/data_profile.md: subjects, minutes, class balance, sampling checks."""
    from formcoach.data import profile

    roots = profile.default_roots()
    if dataset:
        roots = {dataset.value: roots[dataset.value]}
    path = profile.write_profile(roots, out or profile.DEFAULT_OUT)
    console.print(f"[green]wrote[/] {path}")


@data_app.command("make-sessions")
def data_make_sessions(
    device: Annotated[
        list[str] | None, typer.Option(help="MM-Fit watch: sw_l | sw_r (default sw_l).")
    ] = None,
    workout: Annotated[
        list[str] | None, typer.Option(help="Limit to MM-Fit workouts, e.g. w00.")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Output root (default data/processed/mmfit/sessions).")
    ] = None,
) -> None:
    """Cut every MM-Fit workout into replay sessions, one per exercise block (the sets of one
    exercise with the rest around them), for `eval gating-heldout`. See docs/howto/gating.md."""
    from formcoach.data import sessions

    try:
        written = sessions.build_mmfit_sessions(
            None, out or sessions.DEFAULT_OUT, devices=tuple(device or ["sw_l"]), workouts=workout
        )
    except FileNotFoundError as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(f"[green]{len(written)}[/] sessions under {out or sessions.DEFAULT_OUT}")


@data_app.command("make-fixtures", hidden=True)
def data_make_fixtures() -> None:
    """Rebuild the small raw-format fixtures under data/fixtures/ (deterministic)."""
    from formcoach.data import fixtures

    for p in fixtures.build_all():
        console.print(f"  {p.stat().st_size:>9,} {p.relative_to(fixtures.FIXTURE_ROOT)}")


# ---- features --------------------------------------------------------------------------------
@features_app.command("build")
def features_build(
    dataset: Annotated[Dataset | None, typer.Option(help="Limit to one dataset.")] = None,
    fs: Annotated[float, typer.Option(help="Target sampling rate (Hz).")] = 50.0,
    win: Annotated[float, typer.Option(help="Window length (s).")] = 2.0,
    stride: Annotated[float, typer.Option(help="Window stride (s).")] = 1.0,
    force: Annotated[bool, typer.Option(help="Rewrite existing window files.")] = False,
    jobs: Annotated[int, typer.Option(help="Parallel workers (stream files).")] = 4,
) -> None:
    """Resample to 50 Hz, window (2 s / 1 s stride), featurize -> data/processed/<ds>/windows/."""
    from formcoach.signal import build

    written = build.build_features(
        dataset=dataset.value if dataset else None,
        fs=fs,
        win_s=win,
        stride_s=stride,
        force=force,
        jobs=jobs,
    )
    console.print(f"[green]{len(written)}[/] window file(s) written")


# ---- pose ------------------------------------------------------------------------------------
@pose_app.command("extract")
def pose_extract(
    video: Annotated[Path, typer.Option(help="Video file to process.")],
    model: Annotated[str, typer.Option(help="lite | full | heavy")] = "lite",
    out: Annotated[
        Path | None, typer.Option(help="Output pose.parquet (default next to video)")
    ] = None,
    force: Annotated[bool, typer.Option(help="Re-run even if the .done marker exists.")] = False,
) -> None:
    """Run MediaPipe PoseLandmarker over a video -> pose.parquet next to it (checkpointed)."""
    from formcoach.pose import landmarker

    try:
        path = landmarker.extract_video(video, out, variant=model, force=force)
    except (FileNotFoundError, ImportError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(f"[green]wrote[/] {path}")


@pose_app.command("fetch-model")
def pose_fetch_model(
    model: Annotated[str, typer.Option(help="lite | full | heavy")] = "lite",
) -> None:
    """Download the MediaPipe pose model into models/ (skipped when it is already there).

    Needed once before `demo --camera N` (`make setup-live` runs it for you).
    """
    from formcoach.pose import landmarker

    try:
        path = landmarker.fetch_model(model)
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        console.print(f"[bold red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
    console.print(f"[green]pose model ready[/] {path}")


# ---- train -----------------------------------------------------------------------------------
@train_app.command("gate")
def train_gate(
    model: Annotated[str, typer.Option(help="rf | cnn")] = "cnn",
    export_int8: Annotated[bool, typer.Option(help="Also export int8 TFLite + .cc")] = True,
    dataset: Annotated[
        list[Dataset] | None, typer.Option(help="Training datasets (default recofit + mmfit).")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Model path (default models/gate_rf.joblib)")
    ] = None,
    epochs: Annotated[int, typer.Option(help="CNN training epochs (early stopping applies).")] = 30,
) -> None:
    """Train the gate / exercise model on RecoFit + MM-Fit windows.

    `--model rf` writes models/gate_rf.joblib for `--gate laptop`; `--model cnn` (needs
    `uv sync --extra train`) trains the 6-class 1D-CNN, exports int8 TFLite + .cc + preprocess
    header into firmware/model/ and writes reports/gate_cnn_export.md.
    """
    from formcoach.models import train

    names = tuple(d.value for d in dataset) if dataset else ("recofit", "mmfit")
    if model == "rf":
        path = train.train_rf_gate(datasets=names, out=out or train.DEFAULT_OUT)
        console.print(f"[green]wrote[/] {path} (+ .json); use it with `demo --gate laptop`")
        return
    if model != "cnn":
        raise typer.BadParameter("model must be rf or cnn")
    try:
        result = train.train_cnn_gate(
            datasets=names, export_int8=export_int8, epochs=epochs, log=console.print
        )
    except ImportError as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    for k, v in result.items():
        console.print(f"  {k}: {v}")


# ---- eval ------------------------------------------------------------------------------------
@eval_app.command("all")
def eval_all(
    quick: Annotated[
        bool, typer.Option(help="Skip the 94-fold RecoFit RF runs (use 10 subject-grouped folds).")
    ] = False,
) -> None:
    """Regenerate every table and figure under reports/ (what `make eval` runs).

    Runs, in order: data profile, LOSO (energy + RF on RecoFit and MM-Fit, active and
    exercise), RecoFit -> MM-Fit transfer, rep-count baseline, rules validation (design
    thresholds, then calibrated on held-out subjects), gating benchmark on the fixture and the
    team's takes. Full run is about an hour on a 16-core laptop; --quick is ~15 minutes.

    Not run here: `eval gating-heldout` (trains ten models, needs the train extra; see
    docs/howto/gating.md), the CNN reports (`train gate --model cnn`), and the reports that
    need hardware or takes (`eval device`, `eval latency`, `eval transfer`, `eval pose-cost`).
    """
    import subprocess
    import sys

    folds = "10" if quick else "loso"
    steps = [
        ["data", "profile"],
        ["eval", "loso", "--model", "energy", "--dataset", "recofit", "--task", "active"],
        ["eval", "loso", "--model", "energy", "--dataset", "mmfit", "--task", "active"],
        ["eval", "loso", "--model", "rf", "--dataset", "mmfit", "--task", "active"],
        ["eval", "loso", "--model", "rf", "--dataset", "mmfit", "--task", "exercise"],
        [
            "eval",
            "loso",
            "--model",
            "rf",
            "--dataset",
            "recofit",
            "--task",
            "active",
            "--folds",
            folds,
        ],
        [
            "eval",
            "loso",
            "--model",
            "rf",
            "--dataset",
            "recofit",
            "--task",
            "exercise",
            "--folds",
            folds,
        ],
        [
            "eval",
            "loso",
            "--model",
            "rf",
            "--dataset",
            "recofit",
            "--task",
            "active",
            "--test-dataset",
            "mmfit",
        ],
        [
            "eval",
            "loso",
            "--model",
            "rf",
            "--dataset",
            "recofit",
            "--task",
            "exercise",
            "--test-dataset",
            "mmfit",
        ],
        ["eval", "loso", "--model", "rf", "--dataset", "recgym", "--task", "active"],
        ["eval", "loso", "--model", "rf", "--dataset", "recgym", "--task", "exercise"],
        ["eval", "repcount"],
        ["eval", "rules", "--calibrate-out", "src/formcoach/rules/rules.mmfit-pose3d.yaml"],
        ["eval", "rules-heldout"],
        ["eval", "gating"],
    ]
    for step in steps:
        console.print(f"[cyan]$ formcoach {' '.join(step)}[/]")
        rc = subprocess.call([sys.executable, "-m", "formcoach.cli", *step])
        if rc != 0:
            console.print(f"[bold red]step failed (exit {rc}); stopping[/]")
            raise typer.Exit(rc)
    console.print("[green]reports/ regenerated[/]")


class Task(StrEnum):
    active = "active"
    exercise = "exercise"


@eval_app.command("loso")
def eval_loso(
    model: Annotated[str, typer.Option(help="energy | rf | cnn | cnn-int8")] = "rf",
    dataset: Annotated[Dataset, typer.Option()] = Dataset.recofit,
    task: Annotated[Task, typer.Option(help="active (gate) | exercise (5 classes)")] = Task.active,
    folds: Annotated[str, typer.Option(help="'loso' or a fold count (unseen-subject)")] = "loso",
    min_purity: Annotated[float, typer.Option(help="Drop windows below this label purity.")] = 0.8,
    test_dataset: Annotated[
        Dataset | None, typer.Option(help="Cross-dataset: train on --dataset, test on this.")
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Report path override.")] = None,
    epochs: Annotated[int, typer.Option(help="CNN epochs per fold (early stopping applies).")] = 30,
) -> None:
    """Leave-one-subject-out accuracy / macro-F1 / confusion matrix -> reports/loso_<...>.md."""
    from formcoach.eval import loso_cli

    try:
        path = loso_cli.run(
            model=model,
            dataset=dataset.value,
            task=task.value,
            folds=folds,
            min_purity=min_purity,
            test_dataset=test_dataset.value if test_dataset else None,
            out=out,
            log=console.print,
            epochs=epochs,
        )
    except ImportError as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(f"[green]wrote[/] {path}")


@eval_app.command("repcount")
def eval_repcount(
    source: Annotated[str, typer.Option(help="peaks (imu | pose | fused land later)")] = "peaks",
    device: Annotated[str, typer.Option(help="sw_l | sw_r | both")] = "both",
    mode: Annotated[str, typer.Option(help="axis | magnitude")] = "axis",
    prominence_g: Annotated[float, typer.Option(help="Peak prominence in g.")] = 0.15,
    min_distance_s: Annotated[float, typer.Option(help="Minimum peak spacing in s.")] = 0.8,
) -> None:
    """Rep-count MAE against MM-Fit set labels -> reports/baseline_repcount.md."""
    from formcoach.data import convert, mmfit
    from formcoach.eval import repcount

    if source != "peaks":
        stub("eval repcount", 3, f"rep-count MAE for source={source} (pose/fused land in PR 3).")
        return
    devices = ("sw_l", "sw_r") if device == "both" else (device,)
    table = repcount.evaluate(
        convert.PROCESSED_ROOT, mmfit.DEFAULT_ROOT, devices=devices, mode=mode
    )
    console.print(table.to_string(index=False))
    console.print(f"[green]wrote[/] {repcount.DEFAULT_OUT}")


@eval_app.command("rules")
def eval_rules(
    rules: Annotated[
        Path | None, typer.Option(help="rules.yaml to validate (default: packaged)")
    ] = None,
    calibrate_out: Annotated[
        Path | None, typer.Option(help="Also write a percentile-calibrated rules.yaml here.")
    ] = None,
    workout: Annotated[
        list[str] | None, typer.Option(help="Limit to MM-Fit workouts, e.g. w00")
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option(
            help="Report path (default reports/rules_validation.md for rules.yaml, "
            "reports/rules_validation_<name>.md for rules.<name>.yaml)."
        ),
    ] = None,
) -> None:
    """Correct-form pass rate + synthetic perturbation detection on MM-Fit pose -> reports/."""
    from formcoach.eval import rules_eval

    out = out or rules_eval.default_out(rules)
    result = rules_eval.evaluate(
        None, out, rules_path=rules, calibrate_out=calibrate_out, workouts=workout
    )
    console.print(f"reps per exercise: {result['reps']}")
    console.print(f"[green]wrote[/] {out}" + (f" and {calibrate_out}" if calibrate_out else ""))


@eval_app.command("rules-heldout")
def eval_rules_heldout(
    rules: Annotated[
        Path | None, typer.Option(help="rules.yaml to calibrate (default: packaged)")
    ] = None,
    folds: Annotated[int, typer.Option(help="Groups of held-out MM-Fit subjects.")] = 5,
    workout: Annotated[
        list[str] | None, typer.Option(help="Limit to MM-Fit workouts, e.g. w00")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Report (default reports/rules_heldout.md).")
    ] = None,
) -> None:
    """Calibrate rule thresholds on some MM-Fit subjects, judge them on the others, per rule
    -> reports/rules_heldout.md. See docs/howto/rules.md."""
    from formcoach.eval import rules_eval

    path = out or rules_eval.DEFAULT_HELDOUT_OUT
    try:
        res = rules_eval.evaluate_heldout(
            None, path, rules_path=rules, folds=folds, workouts=workout
        )
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(res["faults"].to_string(index=False))
    console.print(f"[green]wrote[/] {path}")


@eval_app.command("gating")
def eval_gating(
    gate: Annotated[
        list[ReplayGate] | None,
        typer.Option(
            help="Gates to benchmark (default always_on, energy, laptop). `recorded` is a "
            "Bench take's own gate, frame by frame."
        ),
    ] = None,
    session: Annotated[
        list[Path] | None,
        typer.Option(help="Session dirs (default: the replay fixture + data/team/*/*)."),
    ] = None,
    rules: Annotated[
        Path | None,
        typer.Option(
            help="Rules for every session (default: a Bench take's own rules, else rules.yaml)."
        ),
    ] = None,
    preroll: Annotated[
        list[float] | None,
        typer.Option(
            help="Frame buffer in seconds, repeatable (e.g. --preroll 0 --preroll 4): frames "
            "from just before the gate opened are processed too. Every session is replayed with "
            "these values, whatever its live run used. Default: none."
        ),
    ] = None,
    team: Annotated[
        bool,
        typer.Option("--team", help="Only the takes under data/team/ (leave the fixture out)."),
    ] = False,
    out: Annotated[Path | None, typer.Option(help="Report (default reports/gating.md).")] = None,
) -> None:
    """Gated vs always-on: frames processed, CPU %, wall time, identical events check, and
    each rep paired with the always-on rep it overlaps -> reports/gating.md."""
    from formcoach.eval import gating
    from formcoach.io.recorder import TEAM_ROOT
    from formcoach.io.replay import FIXTURE_SESSION

    if team and session:
        console.print("[bold red]--team and --session contradict each other; pick one[/]")
        raise typer.Exit(2)
    gates = tuple(g.value for g in gate) if gate else ("always_on", "energy", "laptop")
    takes = sorted(
        p
        for p in TEAM_ROOT.glob("*/*")
        if (p / "imu.parquet").exists() and (p / "pose.parquet").exists()
    )
    if team and not takes and not session:
        console.print(
            f"[bold red]no takes under {TEAM_ROOT}[/] (record them with the Bench: "
            "docs/howto/pilot-recording.md)"
        )
        raise typer.Exit(1)
    sessions = session or ([] if team else [FIXTURE_SESSION]) + takes
    path = out or gating.DEFAULT_OUT
    table = gating.evaluate(
        sessions, gates=gates, out=path, rules_path=rules, prerolls=tuple(preroll or (0.0,))
    )
    console.print(table.to_string(index=False))
    console.print(f"[green]wrote[/] {path}")


@eval_app.command("gating-heldout")
def eval_gating_heldout(
    folds: Annotated[int, typer.Option(help="Groups of held-out MM-Fit subjects.")] = 5,
    epochs: Annotated[int, typer.Option(help="CNN training epochs per fold.")] = 10,
    device: Annotated[str, typer.Option(help="MM-Fit watch whose sessions are used.")] = "sw_l",
    learned: Annotated[
        list[str] | None,
        typer.Option(help="Gates trained per fold: rf, cnn_int8 (default both)."),
    ] = None,
    jobs: Annotated[
        int, typer.Option(help="Sessions replayed at once (about 1 GB of memory each).")
    ] = 4,
    retrain: Annotated[bool, typer.Option(help="Retrain folds that are already saved.")] = False,
    sweep: Annotated[
        bool, typer.Option(help="Also run each gate at other open/hold/frame-buffer settings.")
    ] = True,
    sessions_root: Annotated[
        Path | None, typer.Option(help="Sessions (default data/processed/mmfit/sessions).")
    ] = None,
    rules: Annotated[
        Path | None, typer.Option(help="Rules file (default rules.mmfit-pose3d.yaml).")
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Report (default reports/gating_heldout.md).")
    ] = None,
) -> None:
    """Gated vs always-on vision on whole MM-Fit exercise blocks, every learned gate judged on
    subjects it was not trained on -> reports/gating_heldout.md. Needs `data make-sessions`
    and `features build`; the CNN gates need the train extra. See docs/howto/gating.md."""
    from formcoach.data import sessions
    from formcoach.eval import gating_heldout

    try:
        res = gating_heldout.evaluate(
            sessions_root or sessions.DEFAULT_OUT,
            out or gating_heldout.DEFAULT_OUT,
            folds=folds,
            epochs=epochs,
            device=device,
            learned=tuple(learned) if learned is not None else gating_heldout.LEARNED,
            rules_path=rules or gating_heldout.DEFAULT_RULES,
            jobs=jobs,
            retrain=retrain,
            sweep=gating_heldout.DEFAULT_SWEEP if sweep else None,
            log=console.print,
        )
    except (FileNotFoundError, ImportError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(res["overall"].to_string(index=False))
    console.print(f"[green]wrote[/] {out or gating_heldout.DEFAULT_OUT}")


@eval_app.command("pose-ablation")
def eval_pose_ablation() -> None:
    """MediaPipe Lite / Full / Heavy (YOLO11n optional): agreement, FPS, CPU."""
    stub("eval pose-ablation", 6, "compare pose model variants.")


@eval_app.command("pose-cost")
def eval_pose_cost(
    camera: Annotated[int | None, typer.Option(help="Webcam index (0, 1, ...).")] = None,
    video: Annotated[
        Path | None,
        typer.Option(help="A video file instead of a webcam (detection time only: not paced)."),
    ] = None,
    model: Annotated[
        list[str] | None, typer.Option(help="Pose models to time: lite | full | heavy.")
    ] = None,
    seconds: Annotated[float, typer.Option(help="Length of each measured phase, seconds.")] = 20.0,
    out: Annotated[Path | None, typer.Option(help="Report (default reports/pose_cost.md).")] = None,
) -> None:
    """What pose estimation costs per frame on this laptop: camera alone, then with the pose
    model on every frame -> reports/pose_cost.md. Stand in frame while it runs (about
    `seconds` x (1 + number of models)). Nothing is recorded."""
    from formcoach.eval import pose_cost

    if (camera is None) == (video is None):
        console.print("[bold red]pass --camera N (a webcam) or --video FILE, one of them[/]")
        raise typer.Exit(2)
    try:
        from formcoach.pose import camera as camera_mod
        from formcoach.pose import landmarker

        variants = tuple(model) if model else ("lite",)
        for v in variants:
            if not landmarker.model_path(v).exists():
                raise FileNotFoundError(
                    f"pose model '{v}' is not downloaded: "
                    f"run `formcoach pose fetch-model --model {v}`"
                )
        if camera is not None:
            index = camera

            def open_frames():
                return camera_mod.open_camera(index)

            source = f"webcam {camera}"
        else:
            path = video

            def open_frames():
                return landmarker.open_video(path)

            source = f"video file {path.name} (not paced: fps and cpu_pct are decode speed)"
        console.print(f"[cyan]stand in frame: measuring {source}, {seconds:g} s per phase[/]")
        path_out = out or pose_cost.DEFAULT_OUT
        table = pose_cost.evaluate(
            open_frames, landmarker.make_landmarker, path_out,
            variants=variants, seconds=seconds, source=source, paced=camera is not None,
        )  # fmt: skip
    except (FileNotFoundError, ImportError, RuntimeError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(1) from exc
    console.print(table.to_string(index=False))
    console.print(f"[green]wrote[/] {path_out}")


@eval_app.command("latency")
def eval_latency(
    root: Annotated[Path | None, typer.Option(help="Takes root (default data/team).")] = None,
    out: Annotated[Path | None, typer.Option(help="Report (default reports/latency.md).")] = None,
) -> None:
    """Rep end -> cue on screen, from the Bench takes under data/team -> reports/latency.md."""
    from formcoach.eval import team

    path = out or team.LATENCY_OUT
    try:
        table = team.latency(root, path)
    except FileNotFoundError as exc:
        console.print(f"[yellow]{exc}[/]")
        raise typer.Exit(1) from exc
    console.print(table.to_string(index=False))
    console.print(f"[green]wrote[/] {path}")


@eval_app.command("device")
def eval_device(log: Annotated[Path | None, typer.Option(help="Firmware serial log file")] = None):
    """Parse a firmware serial log (# infer us=... lines) -> reports/device.md."""
    from formcoach.eval import device

    if log is None or not log.exists():
        console.print("[yellow]pass --log <captured serial output>; see docs/howto/cnn-gate.md[/]")
        raise typer.Exit(1)
    out = device.evaluate(log)
    console.print(f"[green]wrote[/] {out}")


@eval_app.command("transfer")
def eval_transfer(
    root: Annotated[Path | None, typer.Option(help="Takes root (default data/team).")] = None,
    out: Annotated[Path | None, typer.Option(help="Report (default reports/transfer.md).")] = None,
) -> None:
    """Public-trained gates on the team's own sensor, from the Bench takes under data/team
    -> reports/transfer.md. The rf gate needs `train gate --model rf`, the cnn gate the train
    extra; a gate that cannot run is left out with a note."""
    from formcoach.eval import team

    path = out or team.TRANSFER_OUT
    try:
        res = team.transfer(root, path)
    except FileNotFoundError as exc:
        console.print(f"[yellow]{exc}[/]")
        raise typer.Exit(1) from exc
    console.print(res["windows"].to_string(index=False))
    console.print(res["states"].to_string(index=False))
    for note in res["notes"]:
        console.print(f"[yellow]{note}[/]")
    console.print(f"[green]wrote[/] {path}")


# ---- demo / record / session ------------------------------------------------------------------
@app.command("demo")
def demo(
    source: Annotated[Source, typer.Option(help="replay | serial | ble")] = Source.replay,
    session: Annotated[
        Path | None, typer.Option(help="Replay session dir (default: the 30 s MM-Fit fixture).")
    ] = None,
    gate: Annotated[
        ReplayGate | None,
        typer.Option(
            help="Gate implementation to use (default: recorded for a Bench take, else always_on)."
        ),
    ] = None,
    as_recorded: Annotated[
        bool | None,
        typer.Option(
            "--as-recorded/--no-as-recorded",
            help="Replay a Bench take the way the live run judged it (default: when the "
            "session's meta.json says Bench).",
        ),
    ] = None,
    exercise: Annotated[
        str | None, typer.Option(help="curl | press | raise | squat (default: session meta)")
    ] = None,
    headless: Annotated[bool, typer.Option(help="No window; print rep/fault events.")] = False,
    port: Annotated[str | None, typer.Option(help="Serial port for --source serial.")] = None,
    out: Annotated[Path | None, typer.Option(help="Write events/frames/session.json here.")] = None,
    speed: Annotated[float, typer.Option(help="Replay pacing: 0 = fastest, 1 = real time.")] = 0.0,
    rules: Annotated[
        Path | None,
        typer.Option(
            help="Rules file override (default: rules.yaml for replay, "
            "rules.mediapipe-webcam.yaml for --camera/--video)."
        ),
    ] = None,
    camera: Annotated[
        int | None,
        typer.Option(help="Live coaching from this webcam index (try 0, then 1, 2 ...)."),
    ] = None,
    video: Annotated[
        Path | None, typer.Option(help="Live coaching from a video file instead of a webcam.")
    ] = None,
    board: Annotated[
        Board | None, typer.Option(help="With --camera: also follow the wearable (ble | serial).")
    ] = None,
    model: Annotated[str, typer.Option(help="Pose model for live mode: lite | full | heavy.")] = (
        "lite"
    ),
    no_log: Annotated[
        bool, typer.Option("--no-log", help="Live mode: do not write a session log.")
    ] = False,
) -> None:
    """Run the full pipeline: IMU source -> gate -> pose -> reps -> rules -> overlay.

    `--source replay` needs no hardware and must always work; it is the demo of record. A Bench
    take (`--session data/team/S1/<id>`) is replayed as recorded: per arm, with the take's own
    rules, overrides and gate, and its per-arm totals are printed (`--no-as-recorded` replays it
    the old way).

    `--camera N` (or `--video FILE`) is the live demo: one window with your skeleton, a rep
    counter per arm, elbow angles and a coaching banner after every rep. Both arms, alternating
    arms or one arm at a time are counted automatically; add `--board ble` to gate it with the
    wearable. Each run is logged to runs/live/<timestamp>/ unless you pass `--no-log`.
    """
    if camera is not None or video is not None:
        if source is not Source.replay:
            console.print(
                f"[bold red]--source {source.value} does not combine with --camera/--video; "
                "use --board ble|serial with --camera[/]"
            )
            raise typer.Exit(2)
        if no_log and out is not None:
            console.print("[bold red]--out and --no-log contradict each other; pick one[/]")
            raise typer.Exit(2)
        if camera is not None and video is not None:
            console.print("[bold red]pass --camera (a webcam) or --video (a file), not both[/]")
            raise typer.Exit(2)
        replay_only = [
            flag
            for flag, used in (
                ("--session", session is not None),
                ("--gate", gate not in (None, ReplayGate.always_on)),
                ("--as-recorded", as_recorded is not None),
                ("--speed", speed != 0.0),
            )
            if used
        ]
        if replay_only:
            console.print(
                f"[bold red]{', '.join(replay_only)} only apply to --source replay; the live demo "
                "uses the wearable's own gate when you pass --board[/]"
            )
            raise typer.Exit(2)
        if port is not None and board is None:
            console.print("[bold red]--port needs --board ble|serial (it names the wearable)[/]")
            raise typer.Exit(2)
        _demo_live(
            camera=camera, video=video, board=board, port=port, exercise=exercise or "curl",
            model=model, rules=rules, headless=headless, out=out, no_log=no_log,
        )  # fmt: skip
        return
    if board is not None or no_log or model != "lite":
        console.print("[bold red]--board, --model and --no-log need --camera or --video[/]")
        raise typer.Exit(2)
    if source is not Source.replay:
        stub(
            f"demo --source {source.value}",
            4,
            f"stream from {source.value}{f' on {port}' if port else ''} through "
            f"gate={(gate or ReplayGate.always_on).value}"
            " (Checkpoint 4 wires the serial/BLE sources)."
            " For live webcam coaching use: formcoach demo --camera N --board ble.",
        )
        return
    from formcoach.app import pipeline
    from formcoach.app.replay_recorded import RECORDED, is_bench_session
    from formcoach.io.replay import FIXTURE_SESSION

    def show(e):
        if e.kind == "rep":
            m = e.payload["metrics"]
            arm = e.payload.get("arm")  # Bench takes count each arm
            console.print(
                f"[green]rep[/]{f' {arm.upper()}' if arm else ''} {e.payload['rep_id'] + 1:>3}"
                f"  t={e.t:8.2f}s  dur={e.payload['duration_s']:.2f}s  "
                f"elbow {m['elbow_min']:.0f}-{m['elbow_max']:.0f} deg"
            )
        elif e.kind == "fault":
            console.print(f"[red]fault[/] {e.payload.get('code')}: {e.payload.get('message', '')}")
        elif e.kind in ("gate_open", "gate_close"):
            console.print(f"[cyan]{e.kind}[/] t={e.t:.2f}s")

    from formcoach.rules.engine import RuleEngine

    session_dir = session or FIXTURE_SESSION
    recorded = as_recorded if as_recorded is not None else is_bench_session(session_dir)
    gate_name = gate.value if gate is not None else (RECORDED if recorded else "always_on")
    if recorded:
        unused = [f for f, used in (("--exercise", exercise), ("--speed", speed)) if used]
        if unused:
            console.print(
                f"[bold red]{', '.join(unused)} do not apply to an as-recorded replay (it uses "
                "the take's own exercise and frame times); add --no-as-recorded[/]"
            )
            raise typer.Exit(2)
        window = "" if headless else "; no window in this mode, events are printed"
        console.print(f"replaying {session_dir} as recorded (gate={gate_name}){window}")
    else:
        console.print(f"replaying {session_dir} (gate={gate_name}, exercise={exercise or 'meta'})")
    # as recorded, the take's own rules file and overrides judge it unless --rules is given
    engine = RuleEngine.from_yaml(rules) if rules is not None or not recorded else None
    try:
        result = pipeline.run_replay(
            session_dir, gate=gate_name, exercise=exercise, headless=headless, out_dir=out,
            on_event=show, speed=speed, rules=engine, as_recorded=recorded,
        )  # fmt: skip
    except (FileNotFoundError, ImportError, ValueError) as exc:
        console.print(f"[bold red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
    s = result.summary
    expected = result.summary.get("meta", {}).get("expected_reps")
    if recorded:
        _print_as_recorded(s, expected)
    else:
        console.print(
            f"reps {s['reps']} (pose) / {s['reps_imu']} (imu) / {s['reps_fused']} (fused)"
            + (f", expected {expected}" if expected is not None else "")
            + f" · faults {s['faults']} · frames processed {s['frames_processed']}/"
            f"{s['frames_total']} ({s['frames_processed_pct']}%) · gated {s['gated_seconds']}s "
            f"of {s['imu_seconds']}s"
        )
    if out:
        console.print(f"wrote {out}/events.parquet frames.parquet session.json")


def _print_as_recorded(s: dict, expected: int | None) -> None:
    """The closing lines of an as-recorded replay: one line per counter (per arm), then faults,
    frames and gate, then any notes (rules substituted, overrides not applied)."""
    from formcoach.app.live import totals_lines

    for line in totals_lines(s["exercise"], s["arms"]) or ["no counting (idle take)"]:
        console.print(escape(line), highlight=False)
    console.print(
        (f"expected {expected} per arm · " if expected is not None else "")
        + f"faults {s['faults']} · frames processed {s['frames_processed']}/{s['frames_total']}"
        f" ({s['frames_processed_pct']}%) · gated {s['gated_seconds']}s of {s['imu_seconds']}s"
    )
    for note in s["notes"]:
        console.print(f"[yellow]note[/] {escape(note)}")


def _live_metric_text(exercise: str, metrics: dict) -> str:
    """The one-line range summary for a ``rep`` line, by exercise (degrees)."""
    if exercise == "squat":
        return f"knee min {metrics['knee_min']:.0f} deg"
    if exercise == "raise":
        return f"abduction peak {metrics['abd_peak']:.0f} deg"
    return f"elbow {metrics['elbow_min']:.0f}-{metrics['elbow_max']:.0f} deg"


def _live_event_printer(exercise: str):
    """``on_event`` callback for the live demo: rep, fault and gate lines, one per event."""

    def show(e) -> None:
        arm = e.payload.get("arm")
        prefix = f"{arm.upper()} " if arm else ""
        if e.kind == "rep":
            p = e.payload
            console.print(
                f"[green]{prefix}rep {p['rep_id'] + 1}[/]  t={e.t:.1f}s  dur={p['duration_s']:.1f}s"
                f"  {_live_metric_text(exercise, p['metrics'])}",
                highlight=False,
            )
        elif e.kind == "fault":
            console.print(
                f"[red]{prefix}{e.payload.get('code')}[/]: {escape(e.payload.get('message', ''))}",
                highlight=False,
            )
        elif e.kind in ("gate_open", "gate_close"):
            console.print(f"[cyan]{e.kind}[/] t={e.t:.1f}s")

    return show


def _demo_live(
    *,
    camera: int | None,
    video: Path | None,
    board: Board | None,
    port: str | None,
    exercise: str,
    model: str,
    rules: Path | None,
    headless: bool,
    out: Path | None,
    no_log: bool,
) -> None:
    """The live branch of ``demo``: pick the log directory, run, print where the log went."""
    from datetime import datetime

    from formcoach.app import live

    if no_log:
        out_dir = None
    elif out is not None:
        out_dir = out
    else:
        out_dir = Path("runs") / "live" / datetime.now().strftime("%Y%m%d-%H%M%S")

    where = f"video {video}" if video is not None else f"camera {camera}"
    quit_hint = "" if headless else "  (press q or Esc in the window to stop)"
    console.print(f"live demo: {where}, exercise={exercise}{quit_hint}", highlight=False)
    if board is not None:
        status_where = "its status prints below" if headless else "the window shows its status"
        console.print(f"looking for the wearable over {board.value}; {status_where}")
    try:
        live.run_live_demo(
            camera=camera,
            video=video,
            board=board.value if board is not None else None,
            port=port,
            exercise=exercise,
            model=model,
            rules=rules,
            headless=headless,
            out_dir=out_dir,
            say=lambda line: console.print(escape(line), highlight=False),
            on_event=_live_event_printer(exercise),
        )
    except (FileNotFoundError, ImportError, OSError, RuntimeError, ValueError) as exc:
        console.print(f"[bold red]{escape(str(exc))}[/]")
        if out_dir is not None and (out_dir / "session.json").exists():
            console.print(f"wrote {out_dir}/events.parquet frames.parquet session.json")
        raise typer.Exit(2) from exc
    if out_dir is not None:
        console.print(f"wrote {out_dir}/events.parquet frames.parquet session.json")


def _open_source(source: Source, port: str | None, duration: float):
    """Serial / BLE / fake IMU source for record and (later) live demo."""
    if source is Source.fake:
        from formcoach.io.fake import FakeSource

        return FakeSource(duration_s=duration if duration > 0 else 10.0)
    if source is Source.serial:
        from formcoach.io.serial_source import SerialSource, list_ports

        if not port:
            ports = list_ports()
            raise FileNotFoundError(
                f"--port is required for --source serial (visible ports: {ports or 'none'})"
            )
        return SerialSource(port)
    if source is Source.ble:
        from formcoach.io.ble import BLESource

        return BLESource(address=port)
    raise ValueError("record needs --source serial|ble|fake")


@app.command("viewer")
def viewer(
    port: Annotated[int, typer.Option(help="Local port to serve on.")] = 8000,
    open_browser: Annotated[
        bool, typer.Option("--open/--no-open", help="Open the page in the default browser.")
    ] = True,
) -> None:
    """Serve the browser BLE live viewer on http://localhost (Chrome or Edge).

    Web Bluetooth needs https or localhost; the hosted copy is on GitHub Pages. See
    docs/howto/ble-viewer.md.
    """
    import webbrowser

    from formcoach.app.viewer import make_server, viewer_url

    try:
        server = make_server(port)
    except OSError as err:
        console.print(f"[red]Cannot listen on port {port}: {err}[/] (try --port {port + 1})")
        raise typer.Exit(1) from err
    url = viewer_url(server)
    console.print(f"BLE viewer: [cyan]{url}[/]  (Chrome or Edge; Ctrl+C to stop)")
    console.print("  WSL: open that URL in Chrome/Edge on Windows (WSL2 forwards localhost).")
    console.print("  Hosted copy: https://nthperson.github.io/BDA696_Group_Project/ble-viewer/")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("viewer stopped")
    finally:
        server.server_close()


class BenchBoard(StrEnum):
    ble = "ble"
    serial = "serial"
    fake = "fake"


@app.command("bench")
def bench(
    camera: Annotated[int | None, typer.Option(help="Webcam index (try 0, then 1, 2 ...).")] = None,
    video: Annotated[Path | None, typer.Option(help="A video file instead of a webcam.")] = None,
    fake: Annotated[
        bool, typer.Option("--fake", help="A synthetic person and a fake watch (no hardware).")
    ] = False,
    exercise: Annotated[
        str, typer.Option(help="curl | press | raise | squat | idle (changeable in the console)")
    ] = "curl",
    model: Annotated[str, typer.Option(help="Pose model: lite | full | heavy.")] = "lite",
    rules: Annotated[
        Path | None,
        typer.Option(help="Rules file (default: the packaged rules.mediapipe-webcam.yaml)."),
    ] = None,
    board: Annotated[
        BenchBoard | None,
        typer.Option(help="Connect this watch at start (ble | serial | fake); or use the console."),
    ] = None,
    port: Annotated[
        str | None, typer.Option(help="With --board: BLE address or serial port (COM5, ...).")
    ] = None,
    http_port: Annotated[int, typer.Option(help="Local port to serve the pages on.")] = (
        DEFAULT_HTTP_PORT
    ),
    video_width: Annotated[
        int, typer.Option(help="Width (px) of the video sent to the pages.")
    ] = VIDEO_WIDTH,
    open_browser: Annotated[
        bool, typer.Option("--open/--no-open", help="Open the lab console in the browser.")
    ] = True,
    preroll: Annotated[
        float,
        typer.Option(
            help="Frame buffer in seconds (0 to 6; 0 = off unless the rules file sets one): "
            "frames from just before the gate opened are counted too. Also a slider in the "
            "console (Frame buffer); Reset there goes back to this value."
        ),
    ] = 2.0,  # ADR-0047: chosen on the pilot's block takes and by eye on the demo laptop
) -> None:
    """FormCoach Bench: the lab console and the coach page in the browser (Chrome, Edge,
    Firefox, Safari), served on http://localhost only.

    Pick exactly one source: `--camera N`, `--video FILE` or `--fake` (a synthetic person and a
    fake watch, for trying the pages without hardware). The watch can be scanned for and
    connected from the console, or at start with `--board`. Ctrl+C stops it and releases the
    camera. Needs the bench extra: `uv sync --extra bench` (`make setup-live`).
    """
    chosen = (("--camera", camera is not None), ("--video", video is not None), ("--fake", fake))
    sources = [flag for flag, used in chosen if used]
    if len(sources) != 1:
        given = f" (got {' and '.join(sources)})" if sources else ""
        console.print(f"[bold red]pass exactly one of --camera N, --video PATH or --fake{given}[/]")
        raise typer.Exit(2)
    if port is not None and board is None:
        console.print("[bold red]--port needs --board ble|serial (it names the watch)[/]")
        raise typer.Exit(2)
    if video_width < 16:
        console.print("[bold red]--video-width must be at least 16 pixels[/]")
        raise typer.Exit(2)
    if not 0 <= preroll <= 6:
        console.print("[bold red]--preroll must be between 0 and 6 seconds[/]")
        raise typer.Exit(2)
    from formcoach.bench.runner import run_bench

    try:
        run_bench(
            camera=camera, video=video, fake=fake, exercise=exercise, model=model, rules=rules,
            board=board.value if board is not None else None, port=port, http_port=http_port,
            open_browser=open_browser, video_width=video_width, preroll=preroll,
            say=lambda line: console.print(escape(line), highlight=False),
        )  # fmt: skip
    except (FileNotFoundError, ImportError, OSError, RuntimeError, ValueError) as exc:
        console.print(f"[bold red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc


@app.command("record")
def record(
    source: Annotated[Source, typer.Option(help="serial | ble | fake")] = Source.serial,
    port: Annotated[str | None, typer.Option(help="e.g. /dev/ttyACM0, COM5 (BLE: address)")] = None,
    subject: Annotated[str, typer.Option(help="Subject code S1..S5")] = "S1",
    exercise: Annotated[str, typer.Option(help="curl | press | raise | squat")] = "curl",
    camera: Annotated[int | None, typer.Option(help="Webcam index; omit for IMU only.")] = None,
    duration: Annotated[float, typer.Option(help="Seconds to record (0 = until Ctrl-C).")] = 0.0,
    notes: Annotated[str, typer.Option(help="Free text stored in meta.json")] = "",
    root: Annotated[Path | None, typer.Option(help="Output root (default data/team).")] = None,
) -> None:
    """Record a session to data/team/<subject>/<session_id>/ (imu.parquet, meta.json, ...).

    Sends START_SESSION to the wearable, streams samples until --duration or Ctrl-C, then
    STOP_SESSION. Run `formcoach session check <dir>` afterwards.
    """
    import time

    from formcoach.io import protocol
    from formcoach.io.recorder import TEAM_ROOT, SessionRecorder

    try:
        src = _open_source(source, port, duration)
    except (ImportError, FileNotFoundError, OSError, RuntimeError) as exc:  # OSError: pyserial
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    if camera is not None:
        console.print(
            "[yellow]camera capture is not wired yet (Checkpoint 4 hardware day); IMU only[/]"
        )
    rec = SessionRecorder(
        subject, exercise, root or TEAM_ROOT, source=source.value, camera=camera, notes=notes,
        device_name=getattr(src, "device_name", None),
    )  # fmt: skip
    rec.start()
    console.print(f"recording {exercise} for {subject} from {source.value} -> {rec.session_dir}")
    if hasattr(src, "send"):
        src.send(protocol.Command.START_SESSION)
    n = 0
    t0 = time.monotonic()
    try:
        for s in src.iter_samples():
            rec.add(s)
            n += 1
            if n % 250 == 0:
                console.print(
                    f"  {n} samples  t={s.t:.1f}s  gate={'on' if s.gate_state else 'off'}"
                )
            if duration > 0 and time.monotonic() - t0 >= duration and source is not Source.fake:
                break
    except KeyboardInterrupt:
        console.print("stopping (Ctrl-C)")
    finally:
        if hasattr(src, "send"):
            src.send(protocol.Command.STOP_SESSION)
        src.close()
        stats = getattr(src, "stats", None)
        extra = (
            {"dropped_by_decoder": stats.dropped, "bad_packets": stats.bad_packets} if stats else {}
        )
        out = rec.finish(extra)
    console.print(f"[green]wrote[/] {out}/imu.parquet meta.json ({n} samples)")
    console.print(f"next: uv run formcoach session check {out}")


@session_app.command("check")
def session_check(session_dir: Annotated[Path, typer.Argument(help="data/team/<S#>/<id>")]):
    """Quality check: sample drops, gate timeline, frames processed, reps vs expected."""
    from formcoach.io import session_check as sc

    if not (session_dir / "imu.parquet").exists():
        console.print(f"[bold red]{session_dir} has no imu.parquet[/]")
        raise typer.Exit(2)
    report = sc.check(session_dir)
    console.print(sc.format_report(report))
    if report["problems"]:
        raise typer.Exit(1)


@session_app.command("set-reps")
def session_set_reps(
    session_dir: Annotated[Path, typer.Argument(help="A kept Bench take: data/team/<S#>/<id>")],
    reps: Annotated[int, typer.Argument(help="Reps you did, per arm (10 for a set of 10).")],
) -> None:
    """Set a kept take's true rep count afterwards (True reps left empty or typed wrong at
    Keep): meta.json and sets.csv, with a note of the change. Then shows the session check."""
    from formcoach.app.capture import set_true_reps
    from formcoach.io import session_check as sc

    try:
        change = set_true_reps(session_dir, reps)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    was = "empty" if change["old"] is None else change["old"]
    console.print(f"[green]true reps[/] of {session_dir}: {was} -> {change['new']}")
    console.print(sc.format_report(sc.check(session_dir)))


@session_app.command("set-form")
def session_set_form(
    session_dir: Annotated[Path, typer.Argument(help="A kept Bench take: data/team/<S#>/<id>")],
    form: Annotated[
        str, typer.Argument(help="clean | partial | no_lockout | bent_elbow | shallow")
    ],
) -> None:
    """Set a kept take's Form label afterwards (a fault set kept as `clean`): meta.json and
    sets.csv, with a note of the change."""
    from formcoach.app.capture import set_form

    try:
        change = set_form(session_dir, form)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    console.print(f"[green]form[/] of {session_dir}: {change['old']} -> {change['new']}")


@device_app.command("check")
def device_check(
    port: Annotated[str, typer.Option(help="Serial port: COM5, /dev/ttyACM0, /dev/cu.usbmodem*")],
    kit: Annotated[str | None, typer.Option(help="Kit label for the log name, e.g. K1")] = None,
    duration: Annotated[float, typer.Option(help="Seconds of still capture.")] = 8.0,
    interactive: Annotated[
        bool, typer.Option(help="Also walk through the button press and shake phases.")
    ] = False,
    log_dir: Annotated[
        Path | None, typer.Option(help="Where to save the log (reports/logs).")
    ] = None,
) -> None:
    """Assembly-day self-test: banner, IMU, gate, BLE, 50 Hz, drops, gravity, gyro bias, inference.

    Saves the raw serial log + JSON under reports/logs/ (feed the .log to `eval device`).
    Needs `uv sync --extra device`.
    """
    from formcoach.io import selftest

    try:
        rep, path = selftest.run_live(
            port, duration_s=duration, kit=kit, interactive=interactive,
            out_dir=log_dir or selftest.DEFAULT_LOG_DIR, say=console.print,
        )  # fmt: skip
    except (ImportError, OSError) as exc:
        console.print(f"[bold red]{exc}[/]")
        raise typer.Exit(2) from exc
    text = selftest.format_report(rep)
    for line in text.splitlines():
        colour = "green" if "[PASS]" in line else ("red" if "FAIL" in line else None)
        console.print(f"[{colour}]{line}[/]" if colour else line)
    console.print(f"log: {path}")
    if not rep.passed:
        raise typer.Exit(1)


if __name__ == "__main__":  # pragma: no cover
    app()
