#!/usr/bin/env node
/*
 * Builds the final presentation from one slide specification:
 *
 *   docs/slides/FormCoach_Final_Presentation.pptx   editable deck with speaker notes
 *   docs/slides/FormCoach_Final_Presentation.pdf    slide PDF for Canvas
 *   docs/slides/speaker-notes.md                    the same notes as Markdown, for reading
 *
 * Both files are drawn from the same list of slides (SLIDES below), so they cannot drift
 * apart: the .pptx through pptxgenjs, the .pdf through an HTML page printed by Chromium.
 * The PDF is therefore NOT an export of the .pptx. If someone edits the .pptx by hand in
 * PowerPoint, export the PDF from PowerPoint instead (File > Export > PDF).
 *
 * Run from the repository root:
 *
 *   npm install --prefix /some/scratch/dir pptxgenjs          # once, outside the repository
 *   NODE_PATH=/some/scratch/dir/node_modules node docs/slides/build_deck.js
 *
 * Options (environment):
 *   PLAYWRIGHT=/path/to/node_modules/playwright   used for the PDF; without it only the
 *                                                  .pptx and the HTML are written
 *   DECK_TMP=/dir                                  where the HTML and slide PNGs go
 *                                                  (default: a folder in the system temp dir)
 *   APPLY_THEME=/path/to/apply_theme.js            writes the deck's colours into its theme
 *
 * Numbers. Every number on a slide is quoted in the speaker notes with its file under
 * reports/. checkSources() below fails the build if a quoted report no longer contains the
 * quoted row, so a regenerated report cannot silently disagree with the deck. The pilot
 * numbers (slide 15 and the lines that quote it) come from docs/STATUS.md, entries of
 * 2026-12-05, until the pilot reports exist; the build prints a reminder when they do.
 *
 * Pictures come from docs/slides/assets/ (made by prep_images.py) and reports/figures/.
 */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const PptxGenJS = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..", "..");
const NAME = "FormCoach_Final_Presentation";
const PPTX_PATH = path.join(__dirname, NAME + ".pptx");
const PDF_PATH = path.join(__dirname, NAME + ".pdf");
const NOTES_PATH = path.join(__dirname, "speaker-notes.md");
const TMP = process.env.DECK_TMP || path.join(os.tmpdir(), "formcoach-deck");

// ---------------------------------------------------------------------------------------
// Source checks
// ---------------------------------------------------------------------------------------

const SOURCE_CHECKS = [
  ["reports/data_profile.md", "subjects: 94 · visits: 126 · hours: 79.4"],
  ["reports/data_profile.md", "rows: 4,703,320 · subjects: 10 · sessions: 50"],
  ["reports/loso_energy_active_recofit_5fold.md", "accuracy **0.688** · macro-F1 **0.668**"],
  ["reports/loso_energy_active_recofit_5fold.md", "| 1 | 59874 | 60926 |"],
  ["reports/loso_energy_active_recofit_5fold.md", "| 0 | 129149 | 26131 |"],
  ["reports/loso_rf_active_recofit_5fold.md", "accuracy **0.872** · macro-F1 **0.867**"],
  ["reports/loso_rf_active_recofit_5fold.md", "| 1 | 25232 | 95568 |"],
  ["reports/loso_rf_active_recofit_5fold.md", "| 0 | 145078 | 10202 |"],
  ["reports/loso_cnn_active_recofit.md", "accuracy **0.840** · macro-F1 **0.837**"],
  ["reports/loso_cnn_active_recofit.md", "| active | 97136 | 23664 |"],
  ["reports/loso_cnn_active_recofit.md", "| idle | 20386 | 134894 |"],
  ["reports/loso_cnn-int8_active_recofit.md", "accuracy **0.835** · macro-F1 **0.832**"],
  ["reports/loso_cnn-int8_active_recofit.md", "| active | 96826 | 23974 |"],
  ["reports/loso_cnn-int8_active_recofit.md", "| idle | 21560 | 133720 |"],
  ["reports/loso_rf_exercise_mmfit.md", "macro-F1 **0.950**"],
  ["reports/transfer_rf_exercise_recofit-to-mmfit.md", "macro-F1 **0.333**"],
  ["reports/gate_cnn_export.md", "| params | 6390.0000 |"],
  ["reports/gate_cnn_export.md", "| tflite_bytes | 16760.0000 |"],
  ["reports/device.md", "| inference time (ms) median / p95 / max | 13.40 / 13.47 / 13.56 |"],
  ["reports/device.md", "| tensor arena used (bytes) | 6196 |"],
  ["reports/baseline_repcount.md", "| curl | 118 | 0.69 |"],
  ["reports/baseline_repcount.md", "| press | 120 | 3.66 |"],
  ["reports/baseline_repcount.md", "| raise | 112 | 1.87 |"],
  ["reports/baseline_repcount.md", "| squat | 128 | 3.71 |"],
  ["reports/rules_validation.md", "| curl | 59 | 599 | 586 | 0.22 |"],
  ["reports/rules_validation.md", "| press | 60 | 598 | 540 | 0.97 |"],
  ["reports/rules_validation.md", "| raise | 56 | 559 | 557 | 0.04 |"],
  ["reports/rules_validation.md", "| squat | 64 | 639 | 637 | 0.03 |"],
  ["reports/rules_heldout.md", "1 of 11 with design thresholds, 6 of 11 calibrated and held out (7 in-sample)"],
  ["reports/gating_heldout.md", "81 exercise blocks from 21 workouts, 10 subjects, watch `sw_l`, 5.1 h"],
  ["reports/gating_heldout.md", "28.3 % of all frames"],
  // firmware settings, all sessions
  ["reports/gating_heldout.md", "| always_on |  | 81 | 5.08 | 100.00 | 100.00 | 100.00 | 2342 | 100.00 | 0 | 0 | 0 | 100.00 | 100.00 | 0.42 | 63.20 | 430 |"],
  ["reports/gating_heldout.md", "| labels |  | 81 | 5.08 | 28.20 |"],
  ["reports/gating_heldout.md", "| cnn_int8 | held out | 81 | 5.08 | 54.60 | 94.90 | 38.70 | 2342 | 93.60 | 151 | 88 | 29 | 97.50 | 16.00 | 0.91 | 42.70 | 175 |"],
  // the live app's setting: firmware gate constants plus a 2 s frame buffer ("Operating points")
  ["reports/gating_heldout.md", "| cnn_int8 | held out | 2 | 6.00 | 2.00 | False | 59.30 | 98.10 | 97.30 | 64 | 38 | 31 | 97.90 | 0.57 | 61.50 | 200 |"],
  ["reports/gating_heldout.md", "| labels |  | 0 | 0.00 | 2.00 | False | 30.80 |"],
  ["reports/pose_cost.md", "| camera only | 601 | 20.0 | 30.0 | 25.7 |"],
  ["reports/pose_cost.md", "| pose lite | 600 | 20.0 | 30.0 | 65.3 | 12.8 |"],
];

const PILOT_REPORTS = ["reports/gating_pilot.md", "reports/latency.md", "reports/transfer.md"];

function checkSources() {
  const cache = {};
  const bad = [];
  for (const [file, needle] of SOURCE_CHECKS) {
    cache[file] = cache[file] || fs.readFileSync(path.join(ROOT, file), "utf8");
    if (!cache[file].includes(needle)) bad.push(`${file}: no longer contains "${needle}"`);
  }
  if (bad.length) {
    throw new Error("A report changed under the deck. Check these numbers on the slides:\n  " + bad.join("\n  "));
  }
  const landed = PILOT_REPORTS.filter((f) => fs.existsSync(path.join(ROOT, f)));
  if (landed.length) {
    console.warn("\nPILOT REPORTS NOW EXIST: " + landed.join(", ") +
      "\n  Swap the pilot numbers (slide 15 and the lines listed in outline.md section 2) for the report's.\n");
  }
}

// ---------------------------------------------------------------------------------------
// Design
// ---------------------------------------------------------------------------------------

const W = 13.333;
const H = 7.5;
const MX = 0.6; // side margin
const CW = W - 2 * MX; // content width

const HEX = {
  ink: "12151C", white: "FFFFFF", slate: "2A3140", panel: "F1F4F6",
  green: "12854A", lime: "46D97A", amber: "9A5B00", red: "C93C3C",
  muted: "5B6676", amberLight: "FFE8B8",
  rule: "D5DBE1", dim: "B9C1CC", // not theme colours: table rules, quiet text on dark
};
const THEME = {
  name: "FormCoach",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: HEX.ink, lt1: HEX.white, dk2: HEX.slate, lt2: HEX.panel,
    accent1: HEX.green, accent2: HEX.lime, accent3: HEX.amber, accent4: HEX.red,
    accent5: HEX.muted, accent6: HEX.amberLight, hlink: "1A6FB5", folHlink: HEX.muted,
  },
};
const SCHEME = {
  ink: "text1", white: "background1", slate: "text2", panel: "background2", green: "accent1",
  lime: "accent2", amber: "accent3", red: "accent4", muted: "accent5", amberLight: "accent6",
};

// Pictures, read once and embedded in both outputs.
const IMG = {};
function img(key, rel) {
  const buf = fs.readFileSync(path.join(ROOT, rel));
  const mime = rel.endsWith(".png") ? "image/png" : "image/jpeg";
  IMG[key] = mime + ";base64," + buf.toString("base64");
}
img("wrist", "docs/slides/assets/title_wrist.jpg");
img("closed", "docs/slides/assets/device_closed.jpg");
img("open", "docs/slides/assets/device_open.jpg");
img("coach", "docs/slides/assets/coach_page.jpg");
img("minutes", "reports/figures/data_profile_minutes.png");

// ---------------------------------------------------------------------------------------
// Slide specification helpers. Units are inches and points.
// ---------------------------------------------------------------------------------------

/** Text box. paras: string | [para]; para: string | {r:[run], bullet, after}; run: string | {t,b,i,c,s}. */
const T = (x, y, w, h, paras, o = {}) => ({ k: "text", x, y, w, h, paras, o });
/** Box. o: {fill, r (corner radius, in), line (colour key)} */
const B = (x, y, w, h, o = {}) => ({ k: "box", x, y, w, h, o });
const I = (x, y, w, h, key, alt) => ({ k: "img", x, y, w, h, key, alt });
/** Table. rows: [[cell]]; cell: string | run | [run]. o: {s, rowH, align:[...], fill, head:false for no header row} */
const TB = (x, y, colW, rows, o = {}) => ({ k: "table", x, y, colW, rows, o });
const BAR = (x, y, w, h, o) => ({ k: "bar", x, y, w, h, o });

const b = (t, c) => ({ t, b: true, c });
const run = (t, o = {}) => ({ t, ...o });

/** A rounded card with a fill. */
const card = (x, y, w, h, fill = "panel") => B(x, y, w, h, { fill, r: 0.09 });

/** Big number with a label under it. */
function stat(x, y, w, big, label, c = "green", o = {}) {
  const bs = o.bs || 34;
  const bh = (bs * 1.25) / 72;
  return [
    T(x, y, w, bh, big, { s: bs, b: true, c, head: true }),
    T(x, y + bh + 0.04, w, o.lh || 0.5, label, { s: o.ls || 13, c: o.lc || "muted" }),
  ];
}

/** Small tag such as PRELIMINARY. */
function tag(x, y, text, o = {}) {
  const w = o.w || 0.11 * text.length + 0.3;
  return [
    B(x, y, w, 0.26, { fill: o.fill || "amber", r: 0.05 }),
    T(x, y, w, 0.26, text, { s: 10, b: true, c: o.c || "white", align: "center", valign: "middle" }),
  ];
}

/** Numbered disc. */
function disc(x, y, d, text, o = {}) {
  return [
    B(x, y, d, d, { fill: o.fill || "green", r: d / 2 }),
    T(x, y, d, d, text, { s: o.s || 14, b: true, c: o.c || "white", align: "center", valign: "middle", head: true }),
  ];
}

/** The system strip in the footer: where this slide sits in the system. */
const STRIP = ["Public data", "Wrist gate", "Camera + pose", "Reps + rules", "Feedback"];
function strip(on) {
  const items = [];
  let x = MX;
  STRIP.forEach((label, i) => {
    const w = 0.085 * label.length + 0.34;
    const active = on.includes(i);
    items.push(B(x, 6.93, w, 0.28, { fill: active ? "green" : "panel", r: 0.14 }));
    items.push(T(x, 6.93, w, 0.28, label, {
      s: 10, b: active, c: active ? "white" : "muted", align: "center", valign: "middle",
    }));
    x += w + 0.1;
  });
  return items;
}

const cite = (text, y = 6.52) => T(MX, y, CW, 0.26, text, { s: 11, c: "muted" });

function notes(slot, time, say, source) {
  return [
    `SPEAKER: ${slot}`,
    `TIME: ${time}`,
    "",
    "SAY (talking points, not a script to read):",
    ...say.map((s) => "- " + s),
    "",
    "SOURCE: " + source,
  ].join("\n");
}

const SLOT = (n) => `[Slot ${n} speaker: name to be assigned]`;

// ---------------------------------------------------------------------------------------
// The slides
// ---------------------------------------------------------------------------------------

const SLIDES = [];

// 1. Title -------------------------------------------------------------------------------
SLIDES.push({
  layout: "TITLE", section: "Overview", title: "FormCoach",
  items: [
    I(W - 5.6, 0, 5.6, H, "wrist", "The FormCoach wearable on a wrist"),
    T(MX, 3.35, 6.6, 1.2, "A wrist sensor that tells the camera when to watch your form", { s: 24, c: "lime", b: true }),
    T(MX, 4.95, 6.6, 0.75, ["Robert Ashe · Christian Byars · Bryce Hall", "Rochelle Reyes · Ruby Rios Ramirez"], { s: 16, c: "white" }),
    T(MX, 5.85, 6.6, 0.6, "BDA 696 · San Diego State University · Fall 2026 · Professor Ryan Lafler", { s: 14, c: "dim" }),
  ],
  notes: notes(SLOT(1), "0:15", [
    "One sentence: we built a wrist wearable and a laptop app that give feedback on weightlifting form, and we'll show it running at the end.",
    "Introduce the five of us by name.",
  ], "Photo: docs/slides/pics/on-wrist-not-as-close-up.jpeg."),
});

// 2. The problem -------------------------------------------------------------------------
{
  const y = 1.8, h = 3.05, w = 5.95, x2 = MX + w + 0.23;
  const side = (x, head, plus, minus, note) => [
    card(x, y, w, h),
    T(x + 0.35, y + 0.28, w - 0.7, 0.45, head, { s: 22, b: true, head: true }),
    ...disc(x + 0.35, y + 0.98, 0.36, "+", { s: 16 }),
    T(x + 0.9, y + 0.95, w - 1.25, 0.42, plus, { s: 17, valign: "middle" }),
    ...disc(x + 0.35, y + 1.53, 0.36, "–", { s: 16, fill: "red" }),
    T(x + 0.9, y + 1.5, w - 1.25, 0.42, minus, { s: 17, valign: "middle" }),
    T(x + 0.35, y + 2.15, w - 0.7, 0.7, note, { s: 13, c: "muted" }),
  ];
  SLIDES.push({
    layout: "LIGHT", section: "Overview", title: "Lifting alone, nobody checks your form",
    items: [
      ...side(MX, "A camera with pose estimation",
        "Sees posture, so it can judge form",
        "Costly on every frame, and always recording",
        "On our demo laptop, pose on every frame takes 65.3% of one processor core, against 25.7% for the camera alone."),
      ...side(x2, "A wrist motion sensor",
        "Cheap and always on",
        "Cannot see posture",
        "Wrist sensors already find and count exercise repetitions (Morris et al., 2014)."),
      B(MX, 5.1, CW, 1.15, { fill: "slate", r: 0.09 }),
      T(MX + 0.35, 5.22, CW - 0.7, 0.45, "FormCoach combines the two: the wrist sensor decides when the camera is analyzed", { s: 20, b: true, c: "white" }),
      T(MX + 0.35, 5.72, CW - 0.7, 0.4, "For people who train at home, and possibly for physical-therapy patients between visits", { s: 14, c: "dim" }),
      cite("Morris et al. (2014). Laptop measurement: reports/pose_cost.md in the project repository."),
    ],
    notes: notes(SLOT(1), "0:45", [
      "Faults like a half-range curl or swinging the weight are easy for an observer to see and hard to feel yourself.",
      "A camera with pose estimation can see them. But it is the most expensive step on a laptop without a graphics card, and a camera that is always on records far more than it needs.",
      "We measured the cost on the laptop we use for the demo: the camera alone uses 25.7% of one processor core; with pose estimation on every frame it is 65.3%. One pose detection takes 12.8 ms.",
      "Wrist sensors already detect and count exercise cheaply (Morris et al., 2014). They cannot judge posture.",
      "Who it is for: people training at home, and potentially physical-therapy patients between visits.",
    ], "docs/report/draft.md section 1; reports/pose_cost.md (Windows laptop, 16 logical CPUs, webcam, 20 s per phase: camera only 25.7% of one core at 30.0 frames/s; MediaPipe Lite on every frame 65.3%, 12.8 ms median per detection)."),
  });
}

// 3. The idea ----------------------------------------------------------------------------
{
  const rx = 6.75, rows = [1.8, 3.42, 5.04];
  const chips = [["Curl", 0.9], ["Overhead press", 1.75], ["Lateral raise", 1.5], ["Squat", 0.95]];
  const chipItems = [];
  let cx = MX;
  for (const [label, w] of chips) {
    chipItems.push(B(cx, 2.2, w, 0.46, { fill: "panel", r: 0.23 }));
    chipItems.push(T(cx, 2.2, w, 0.46, label, { s: 15, b: true, align: "center", valign: "middle" }));
    cx += w + 0.12;
  }
  const step = (i, pic, head, body) => [
    ...disc(rx, rows[i] + 0.45, 0.5, String(i + 1)),
    ...pic,
    T(rx + 3.05, rows[i] + 0.1, 2.93, 1.25, [{ r: [b(head)], after: 3 }, body], { s: 14, valign: "middle" }),
  ];
  SLIDES.push({
    layout: "LIGHT", section: "Overview", title: "A cheap sensor decides when the costly model runs",
    items: [
      T(MX, 1.8, 5.5, 0.3, "FOUR DUMBBELL EXERCISES", { s: 12, b: true, c: "muted" }),
      ...chipItems,
      T(MX, 3.0, 5.5, 0.3, "WHAT THE USER GETS", { s: 12, b: true, c: "muted" }),
      T(MX, 3.32, 5.5, 0.75, "A rep count and one form cue for every repetition", { s: 20, b: true }),
      card(MX, 4.35, 5.6, 1.9),
      T(MX + 0.3, 4.55, 5.0, 0.3, "THE QUESTION WE SET OUT TO TEST", { s: 12, b: true, c: "green" }),
      T(MX + 0.3, 4.9, 5.0, 1.2, "The same feedback as an always-on camera, from a fraction of the frames?", { s: 20, b: true, i: true }),
      ...step(0, [I(rx + 0.7, rows[0], 2.1, 1.4, "closed", "The wearable with its lid on")],
        "On the wrist", "A very small neural network answers one question: is this person exercising right now?"),
      ...step(1, [
        B(rx + 0.7, rows[1] + 0.42, 2.1, 0.56, { fill: "lime", r: 0.08 }),
        T(rx + 0.7, rows[1] + 0.42, 2.1, 0.56, "GATE OPEN", { s: 16, b: true, c: "ink", align: "center", valign: "middle", head: true }),
      ], "Only then", "the laptop analyzes the camera: body pose, joint angles, each repetition."),
      ...step(2, [I(rx + 0.7, rows[2] + 0.08, 2.1, 1.243, "coach", "The FormCoach coach page")],
        "On screen", "The rep count, and one cue for the rep you just did."),
    ],
    notes: notes(SLOT(1), "0:45", [
      "The wearable runs a very small neural network that answers one question: is this person exercising right now?",
      "Only when the answer is yes does the laptop analyze the camera. We call that signal the gate.",
      "Scope: four dumbbell exercises. The output is a rep count and one form cue per repetition.",
      "The question we set out to test: do we get the same feedback as an always-on camera from a fraction of the frames?",
      "We will show three things: the gate works on people it has never seen, it runs on a wearable that costs about $35 in parts, and gated feedback comes close to an always-on camera.",
    ], "docs/report/draft.md sections 1 and 5. Pictures: docs/slides/pics/ (the coach page screenshot is from a practice session, taken without a watch connected: its status bar reads NO WATCH)."),
  });
}

// 4. Data sources ------------------------------------------------------------------------
{
  const sw = 2.85, gap = (CW - 4 * sw) / 3;
  const stats = [["114", "people"], ["158 h", "of recorded exercise sessions"], ["≈ 29 million", "six-axis sensor samples"], ["≈ 7 GB", "of raw data"]];
  const statItems = [];
  stats.forEach(([big, label], i) => {
    const x = MX + i * (sw + gap);
    statItems.push(card(x, 1.8, sw, 1.12));
    statItems.push(T(x + 0.25, 1.86, sw - 0.4, 0.6, big, { s: 30, b: true, c: "green", head: true }));
    statItems.push(T(x + 0.25, 2.48, sw - 0.4, 0.3, label, { s: 13, c: "muted" }));
  });
  SLIDES.push({
    layout: "LIGHT", section: "Data", title: "Three public datasets: 114 people, 158 hours",
    items: [
      ...statItems,
      TB(MX, 3.12, [2.2, 3.31, 3.31, 3.31], [
        ["", "RecoFit", "MM-Fit", "RecGym"],
        [b("People, hours"), "94 people, 79.4 h", "10 people, 13.7 h", "10 people, 65.3 h"],
        [b("Sensor"), "forearm, 50 Hz", "two smartwatches, 100 Hz", "wrist, pocket, leg; 20 Hz"],
        [b("Labels"), "75 activities", "616 sets with rep counts; 3-D pose", "12 workouts"],
        [b("Format, size"), "MATLAB, 3.1 GB", "NumPy and CSV, 3.6 GB", "CSV, 475 MB"],
        [b("License"), "CDLA-Permissive-2.0", "MIT", "CC BY 4.0"],
      ], { s: 13.5, rowH: 0.4 }),
      T(MX, 5.68, CW, 0.36, [{ r: [b("After preparation: 597,453 labelled windows × 63 features"), run("   (course minimum: 25,000 × 15)", { c: "muted" })] }], { s: 18 }),
      T(MX, 6.1, CW, 0.3, "Known problems: RecoFit's sensor is on the forearm, not the wrist · MM-Fit has only 10 people · RecGym is rescaled to 0–1, so it is never mixed with the others", { s: 12.5, c: "muted" }),
      cite("Data: Morris et al. (2014); Strömbäck et al. (2020); Bian & Lukowicz (2025)."),
      ...strip([0]),
    ],
    notes: notes(SLOT(2), "1:15", [
      "All three are public datasets of people exercising while wearing motion sensors. Each sample is six numbers: acceleration and rotation on three axes.",
      "Why three: RecoFit has many people, which lets us test on people the model never saw. MM-Fit is the only one with body pose and rep counts for all four of our exercises. RecGym is a third group used as a cross-check.",
      "Size: after preparation this is 597,453 labelled examples with 63 features each, well past the course minimum of 25,000 by 15.",
      "Known problems: RecoFit's sensor is on the forearm, not the wrist. MM-Fit has only 10 people. RecGym's values are rescaled to 0 to 1, so we never mix it with the other two.",
      "One command per dataset downloads it, checks it against a checksum, and records the source and license. No raw data is in the repository.",
    ], "reports/data_profile.md (subjects, hours); docs/report/draft.md Table 1 and section 2 (formats, sizes, licenses, about 29 million samples); data/MANIFEST.md. 158 h = 79.4 + 13.7 + 65.3. 597,453 = 276,080 + 95,849 + 225,524 windows (reports/loso_rf_active_recofit.md, _mmfit.md, _recgym.md)."),
  });
}

// 5. Data processing ---------------------------------------------------------------------
{
  const sw = 2.25, gap = (CW - 5 * sw) / 4, y = 1.8, h = 1.9;
  const steps = [
    "3 formats become one schema, with standard units and one clock: 314 Parquet files",
    "97 original labels become 6 classes: curl, press, raise, squat, other exercise, idle",
    "Resample to 50 Hz, the rate of our wearable. Cut two-second windows, one per second",
    "Keep windows where at least 80% of the samples share one label: 597,453 windows",
    "Store each window twice: the raw 100 × 6 signal, and 63 features",
  ];
  const items = [];
  steps.forEach((s, i) => {
    const x = MX + i * (sw + gap);
    items.push(card(x, y, sw, h));
    items.push(T(x + 0.2, y + 0.14, 0.6, 0.42, String(i + 1), { s: 22, b: true, c: "green", head: true }));
    items.push(T(x + 0.2, y + 0.62, sw - 0.4, h - 0.72, s, { s: 13 }));
  });
  SLIDES.push({
    layout: "LIGHT", section: "Data", title: "Three formats become 597,453 labelled windows",
    items: [
      ...items,
      I(MX, 3.92, 5.2, 2.6, "minutes", "Bar chart: minutes per class and dataset, log scale"),
      T(6.15, 3.95, W - MX - 6.15, 2.6, [
        { r: [b("Very unbalanced. "), "In RecoFit, idle time outweighs lateral raise by more than 100 to 1, and our four exercises are 6.5% of recorded time. So we report macro-F1, which weights every class equally."], after: 8 },
        { r: [b("Room to save. "), "Only 25% of MM-Fit recording time is inside an exercise set, so a perfect gate could skip about three quarters of the frames."], after: 8 },
        { r: [b("Tools. "), "NumPy, pandas, PyArrow, SciPy, DuckDB. One process per recording: about 3\u00A0GB of memory, features built in about 35\u00A0seconds. At about 7\u00A0GB, no Dask or Spark was needed."] },
      ], { s: 14 }),
      T(MX, 6.56, 5.2, 0.24, "Minutes per class and dataset (log scale)", { s: 11, c: "muted" }),
      ...strip([0]),
    ],
    notes: notes(SLOT(2), "1:15", [
      "The three datasets come in three formats with different units, rates and label names. Loaders convert them into one common layout so every later step treats them the same way.",
      "50 Hz is the rate of our own wearable, so the models train on data that looks like what the device will produce.",
      "The 63 features are nine statistics, such as the dominant frequency, on each of the six sensor axes and on overall acceleration.",
      "What the chart shows: the data is very unbalanced. In RecoFit, idle time outweighs lateral raise by more than 100 to 1, and our four exercises are 6.5% of recorded time. That is why our results use macro-F1, a score that weights every class equally.",
      "One more finding that matters later: only 25% of MM-Fit recording time is inside an exercise set. So a perfect gate would let the camera skip about three quarters of the frames.",
      "Each recording is processed independently and in parallel. At about 7 GB that was enough; we did not need Dask or Spark, and we say so.",
    ], "reports/data_profile.md and reports/figures/data_profile_minutes.png; docs/report/draft.md sections 3 and 4 (314 files, 97 labels, 80% purity, 63 features, about 3 GB and 35 seconds, 6.5%, 100 to 1). 25% = 23,955 active of 95,849 MM-Fit windows (reports/loso_rf_active_mmfit.md). Slide 10 uses a different base: 28.3% of the frames of the benchmark's exercise blocks."),
  });
}

// 6. Architecture ------------------------------------------------------------------------
{
  const items = [];
  const band = (y, h, head) => {
    items.push(B(MX, y, CW, h, { fill: "panel", r: 0.09 }));
    items.push(T(MX + 0.25, y + 0.12, CW - 0.5, 0.3, head, { s: 14, b: true }));
  };
  const flow = (x0, y, h, w, gap, labels) => {
    labels.forEach((l, i) => {
      const x = x0 + i * (w + gap);
      items.push(B(x, y, w, h, { fill: "white", r: 0.07, line: "rule" }));
      items.push(T(x + 0.08, y + 0.05, w - 0.16, h - 0.1, l, { s: 12.5, align: "center", valign: "middle" }));
      if (i < labels.length - 1) items.push({ k: "arrow", x: x + w + 0.02, y: y + h / 2, w: gap - 0.04 });
    });
    return x0 + labels.length * (w + gap) - gap;
  };
  band(1.75, 2.0, "On the wrist: Seeed XIAO ESP32-S3 with a Bosch BMI160 motion sensor");
  flow(MX + 0.25, 2.25, 1.32, 1.55, 0.22, [
    [{ r: [b("Motion sensor")], after: 2 }, "50 times a second, 6 axes"],
    [{ r: [b("Last 2 seconds")], after: 2 }, "100 × 6 samples"],
    [{ r: [b("8-bit CNN", "green")], after: 2 }, "activity recognition: exercise or not? Every 0.5 s"],
    [{ r: [b("Gate")], after: 2 }, "opens after 1 s of exercise, closes after 6 s idle"],
    [{ r: [b("Bluetooth LE")], after: 2 }, "samples and gate state to the laptop"],
  ]);
  items.push(I(10.15, 1.87, 2.35, 1.763, "open", "The wearable with its lid off"));
  band(3.9, 2.0, "On the laptop: one Python program, no graphics card. The exercise is chosen in the app");
  const end = flow(MX + 0.25, 4.4, 1.32, 1.36, 0.2, [
    [{ r: [b("Gate")], after: 2 }, "plus a 2 s frame buffer"],
    [{ r: [b("Webcam")], after: 2 }, "frames analyzed only while the gate is open"],
    [{ r: [b("MediaPipe pose")], after: 2 }, "33 body landmarks"],
    [{ r: [b("Joint angles")], after: 2 }, "in degrees"],
    [{ r: [b("Rep counting")], after: 2 }, "each arm"],
    [{ r: [b("16 form rules")], after: 2 }, "one cue per rep"],
  ]);
  items.push({ k: "arrow", x: end + 0.02, y: 4.4 + 0.66, w: 0.2 });
  items.push(I(end + 0.25, 4.38, 2.3, 1.361, "coach", "The coach page: rep counts and one cue"));
  const facts = [
    [b("Activity recognition: "), "the wrist CNN decides exercise or not. Which exercise it is, you choose in the app."],
    [b("Random forest: "), "not in this pipeline. It is our comparison model, on the laptop only (next slide)."],
    [b("About $35 in parts, "), "band and case included. Five built. The laptop side also runs on recorded sessions."],
  ];
  const fw = (CW - 2 * 0.2) / 3;
  facts.forEach((r, i) => {
    const x = MX + i * (fw + 0.2);
    items.push(B(x, 6.0, fw, 0.74, { fill: "white", r: 0.07, line: "rule" }));
    items.push(T(x + 0.15, 6.0, fw - 0.3, 0.74, [{ r }], { s: 11.5, valign: "middle" }));
  });
  items.push(cite("Pose model: Bazarevsky et al. (2020). Rules instead of a trained fault classifier: no public form-fault labels for these exercises (Parmar et al., 2022).", 6.82));
  SLIDES.push({
    layout: "LIGHT", section: "System", title: "How it works: the wrist decides, the laptop looks",
    items,
    notes: notes(SLOT(3) + " (technical)", "1:20", [
      "Top row, on the wrist: the sensor is read 50 times a second. Every half second, a neural network classifies the last two seconds. The result and the raw samples go to the laptop over Bluetooth Low Energy.",
      "This is where the activity recognition is. The network on the wrist recognizes one thing: exercise, or not exercise. That decision is the gate. It opens after one second of detected exercise and closes after six seconds of idle.",
      "Which exercise is being done (curl, press, raise or squat) is chosen in the app. Recognizing the exercise automatically was tested offline (slide 9); it is not in the live system.",
      "Bottom row, on the laptop: while the gate is open, the app takes webcam frames, runs MediaPipe pose estimation (Bazarevsky et al., 2020) to find 33 body landmarks, turns them into joint angles, finds each repetition, and checks it against rules.",
      "The frame buffer: the laptop keeps the last two seconds of camera frames while the gate is closed, and analyzes them first when it opens. Slide 10 shows why it is there.",
      "The random forest on the next slides is not in this pipeline. It is a comparison model that runs only on the laptop.",
      "Why it is split this way: the gate has plenty of labelled data and a hard memory limit, which suits a tiny learned model. Form faults have no public labels for our exercises (Parmar et al., 2022), so form is judged by 16 written rules that can be read and tested.",
      "One wearable costs about $35 in parts, including the band, the printed case and the hardware. The whole laptop pipeline also runs on recorded sessions, so nothing in our analysis depended on the hardware working.",
    ], "docs/report/draft.md section 5; docs/02-system-design.md; docs/devices.md (kits K1 to K5); docs/DECISIONS.md ADR-0047 (the live app starts with a 2 s frame buffer). The exercise is chosen in the app: docs/howto/bench.md and LiveSession.set_exercise in src/formcoach/app/session.py. Cost: Robert's estimate of 2026-12-06 from the prices paid for the parts, including the band, the printed case and hardware (not a file under reports/). Pictures: docs/slides/pics/lid-off-close-up.jpeg and FormCoach_coach_page.png."),
  });
}

// 7. Models ------------------------------------------------------------------------------
{
  const cw = (CW - 2 * 0.22) / 3, cy = 1.78, ch = 2.95;
  const models = [
    {
      tag: "BASELINE", fill: "muted", name: "Motion-energy threshold",
      what: "If the wrist moves a lot, call it exercise. One number, nothing learned.",
      why: "the simplest gate that could work. A model has to beat it to earn its place on the device.",
      fact: "Runs anywhere", factC: "muted",
    },
    {
      tag: "COMPARISON", fill: "slate", name: "Random forest",
      what: "200 decision trees on 63 hand-built features.",
      why: "a strong, standard model. It shows how good a gate can be on this data.",
      fact: "Laptop only: cannot run on the wearable", factC: "amber",
    },
    {
      tag: "DEPLOYED ON THE WEARABLE", fill: "green", name: "1-D CNN",
      what: "Trained on the raw 2-second window (100 × 6 samples), then converted to 8-bit.",
      why: "the only one of the three that can be converted to run on the wearable’s chip.",
      fact: "6,390 parameters → 16.8 KB, on the wrist", factC: "green",
    },
  ];
  const cards = [];
  models.forEach((m, i) => {
    const x = MX + i * (cw + 0.22);
    cards.push(B(x, cy, cw, ch, i === 2 ? { fill: "panel", r: 0.09, line: "green", lw: 2.25 } : { fill: "panel", r: 0.09 }));
    cards.push(...tag(x + 0.25, cy + 0.18, m.tag, { fill: m.fill }));
    cards.push(T(x + 0.25, cy + 0.54, cw - 0.5, 0.36, m.name, { s: 17, b: true, head: true }));
    cards.push(T(x + 0.25, cy + 0.94, cw - 0.5, 0.64, m.what, { s: 12.5, c: "muted" }));
    cards.push(T(x + 0.25, cy + 1.62, cw - 0.5, 0.72, [{ r: [b("Why: "), m.why] }], { s: 13 }));
    cards.push(T(x + 0.25, cy + 2.42, cw - 0.5, 0.4, m.fact, { s: 13, b: true, c: m.factC, valign: "middle" }));
  });
  const by = 4.9;
  SLIDES.push({
    layout: "LIGHT", section: "System", title: "Three gate models, each chosen for a reason",
    items: [
      ...cards,
      B(MX, by, 4.3, 1.52, { fill: "slate", r: 0.09 }),
      T(MX + 0.3, by + 0.14, 3.7, 0.62, "Every score comes from people the model never saw", { s: 16, b: true, c: "white" }),
      T(MX + 0.3, by + 0.8, 3.7, 0.62, "Subject-grouped folds. Testing on people from the training data would overstate how it works for a new user.", { s: 11.5, c: "dim" }),
      T(5.2, by, 4, 0.28, "WHAT WE REFINED", { s: 12, b: true, c: "muted" }),
      T(5.2, by + 0.3, W - MX - 5.2, 1.22, [
        { r: [b("Rep counter: "), "fixed angle limits counted nothing on MM-Fit. The limits now adapt to the recent range of motion."], bullet: true, after: 4 },
        { r: [b("Rule thresholds: "), "textbook values failed. They are now calibrated from real repetitions."], bullet: true, after: 4 },
        { r: [b("8-bit conversion: "), "cost 0.5 points of macro-F1, under our 2-point limit. No retraining was needed."], bullet: true },
      ], { s: 12.5 }),
      cite("Not done: hyperparameter tuning and ablations.   Pedregosa et al. (2011); David et al. (2021); Jacob et al. (2018)."),
      ...strip([1]),
    ],
    notes: notes(SLOT(3) + " (technical)", "1:25", [
      "Three models, three jobs. Say the job first each time.",
      "The baseline is the floor: if the wrist is moving a lot, call it exercise. It costs nothing, so a model has to beat it to earn its place in the device's memory.",
      "The random forest is the comparison: a strong, standard model on 63 hand-built features. It runs only on the laptop and was never meant for the wearable. It tells us how good a gate can be on this data, so we can see what the small model gives up.",
      "The CNN is the one we deploy. It learns its own features from the raw signal, and it is the only one of the three that can be converted to 8-bit numbers and run on the microcontroller (David et al., 2021; Jacob et al., 2018). On the next slide, 'our CNN, as trained' and 'our CNN on the wearable' are the same model before and after that conversion.",
      "Evaluation design: every score is from held-out people, in subject-grouped folds. Testing on people who are also in the training data would overstate how well the model works for a new user.",
      "Three things changed during development. The rep counter first used fixed angle limits and counted nothing on MM-Fit; limits that adapt to the recent range of motion fixed it. Rule thresholds written from anatomy failed, so they are now calibrated from real repetitions. Converting the CNN to 8-bit cost 0.5 points of macro-F1, under our 2-point limit, so we did not need quantization-aware training.",
      "Not done: hyperparameter tuning and ablations.",
    ], "docs/report/draft.md sections 5 and 6; reports/gate_cnn_export.md (6,390 parameters, 16,760 bytes); 0.5 points = macro-F1 0.837 (reports/loso_cnn_active_recofit.md) against 0.832 (reports/loso_cnn-int8_active_recofit.md)."),
  });
}

// 8. Result 1: the gate ------------------------------------------------------------------
{
  const sw = (CW - 2 * 0.215) / 3;
  const stats = [["16.8 KB", "model size on the wearable"], ["6.2 KB", "working memory, of a 40 KB budget"], ["13.4 ms", "per decision, one every 500 ms"]];
  const statItems = [];
  stats.forEach(([big, label], i) => {
    const x = MX + i * (sw + 0.215);
    statItems.push(card(x, 5.62, sw, 1.06));
    statItems.push(T(x + 0.25, 5.69, 1.75, 0.92, big, { s: 26, b: true, c: "green", head: true, valign: "middle" }));
    statItems.push(T(x + 2.05, 5.69, sw - 2.25, 0.92, label, { s: 13, c: "muted", valign: "middle" }));
  });
  SLIDES.push({
    layout: "LIGHT", section: "Results", title: "The gate works on new people and fits on the device",
    items: [
      BAR(MX, 1.75, 5.0, 3.7, {
        title: "Macro-F1 on people never seen in training",
        labels: ["Baseline: energy threshold", "Comparison: random forest", "Our CNN, as trained", "Our CNN on the wearable"],
        values: [0.668, 0.867, 0.837, 0.832],
        colors: ["muted", "slate", "lime", "green"],
      }),
      TB(5.9, 1.8, [3.03, 0.95, 0.95, 0.95, 0.95], [
        ["Gate model", "Accuracy", "Macro-F1", "Exercise caught", "False openings"],
        [[b("Baseline: "), "energy threshold"], "0.688", "0.668", "50%", "17%"],
        [[b("Comparison: "), "random forest"], "0.872", "0.867", "79%", "7%"],
        [[b("Our CNN"), ", as trained"], "0.840", "0.837", "80%", "13%"],
        [b("Our CNN on the wearable (8-bit)", "green"), b("0.835"), b("0.832"), b("80%"), b("14%")],
      ], { s: 13, rowH: [0.62, 0.42, 0.42, 0.42, 0.42], align: ["left", "center", "center", "center", "center"] }),
      T(5.9, 4.14, 6.83, 0.26, "RecoFit, 94 people, 5 subject-grouped folds", { s: 12, c: "muted" }),
      T(5.9, 4.42, 6.83, 1.16, [
        { r: [b("Why not deploy the forest? "), "It scores highest, but it cannot run on the wearable. The CNN can, and converting it to 8-bit cost half a point (0.837 to 0.832)."], after: 5 },
        { r: [b("The two kinds of error are not equal. "), "A missed window can lose a rep; a false opening only wastes camera frames. On the costlier error the wearable’s CNN is level with the forest."] },
      ], { s: 12.5 }),
      ...statItems,
      ...strip([1]),
    ],
    notes: notes(SLOT(4) + " (technical)", "1:15", [
      "Read the chart left to right as the three jobs from the last slide: the baseline, the comparison, and our CNN, shown twice: as trained on the laptop, and as it runs on the wearable after conversion to 8-bit.",
      "Both learned models clearly beat the baseline, which catches only half of the exercise windows.",
      "The forest scores three points higher than the CNN, but it cannot run on the wearable. The CNN can, and converting it cost half a point: 0.837 to 0.832.",
      "Now look at the two kinds of error. The forest and the CNN catch about the same share of exercise. The CNN's extra errors are false openings.",
      "For a gate those errors are not equal. A missed window can lose a repetition. A false opening only wastes some camera frames. On the error that matters more, the model on the wearable is level with the forest.",
      "On the device: the model is 16.8 KB, it uses 6.2 KB of a 40 KB memory budget, and one decision takes 13.4 ms, under 3% of the half second between decisions.",
    ], "reports/loso_energy_active_recofit_5fold.md, reports/loso_rf_active_recofit_5fold.md, reports/loso_cnn_active_recofit.md, reports/loso_cnn-int8_active_recofit.md. 'Exercise caught' and 'false openings' are computed from the confusion matrices in those files (for example 8-bit CNN: 96,826 of 120,800 exercise windows caught; 21,560 of 155,280 idle windows called exercise). Device: reports/gate_cnn_export.md (16,760 bytes), reports/device.md (6,196 bytes of tensor arena, 13.40 ms median; kit K1); the 40 KB budget is from docs/report/draft.md Table 9."),
  });
}

// 9. Result 2: recognition, reps, rules, and the pilot -----------------------------------
{
  const w = 3.9, gap = (CW - 3 * w) / 2, y = 1.78, h = 3.66;
  const x1 = MX, x2 = MX + w + gap, x3 = MX + 2 * (w + gap);
  const head = (x, title, sub, subH = 0.26) => [
    card(x, y, w, h),
    T(x + 0.25, y + 0.2, w - 0.5, 0.32, title, { s: 17, b: true, head: true }),
    T(x + 0.25, y + 0.56, w - 0.5, subH, sub, { s: 12, c: "muted" }),
  ];
  const py = 5.6, ph = 1.04;
  SLIDES.push({
    layout: "LIGHT", section: "Results", title: "What transfers, and what works on our own wearable",
    items: [
      // Column 1: recognizing the exercise (offline)
      ...head(x1, "Recognizing which exercise", "offline test with a random forest; in the live system you choose the exercise", 0.46),
      ...stat(x1 + 0.25, y + 1.12, w - 0.5, "0.950", "macro-F1, new people, same dataset (MM-Fit)", "green", { bs: 30, lh: 0.28 }),
      ...stat(x1 + 0.25, y + 2.05, w - 0.5, "0.333", "trained with the sensor on the forearm (RecoFit), tested with it on the wrist (MM-Fit)", "red", { bs: 30, lh: 0.5 }),
      T(x1 + 0.25, y + 3.22, w - 0.5, 0.3, "A next step, with data from our own sensor", { s: 12, c: "muted" }),
      // Column 2: reps
      ...head(x2, "Counting repetitions", "mean error per set, MM-Fit"),
      TB(x2 + 0.2, y + 0.98, [1.1, 1.3, 1.1], [
        ["", "Wrist peaks (baseline)", "From pose"],
        [b("Curl"), "0.69", b("0.22", "green")],
        [b("Press"), "3.66", b("0.97", "amber")],
        [b("Raise"), "1.87", b("0.04", "green")],
        [b("Squat"), "3.71", b("0.03", "green")],
      ], { s: 13, rowH: [0.6, 0.4, 0.4, 0.4, 0.4], align: ["left", "center", "center"], fill: "white" }),
      T(x2 + 0.25, y + 3.24, w - 0.5, 0.3, "From pose, press loses about one rep per set", { s: 12, c: "muted" }),
      // Column 3: rules
      ...head(x3, "Form rules, a first set", "not our main contribution; written without an expert", 0.46),
      ...stat(x3 + 0.25, y + 1.12, w - 0.5, "1 → 6 of 11", "rules that pass 90% of normal reps and catch 90% of the fault: textbook thresholds, then calibrated on other people (7 on the same people)", "green", { bs: 30, lh: 0.66, ls: 12 }),
      T(x3 + 0.25, y + 2.5, w - 0.5, 1.06, [{ r: [b("Enough for useful cues. ", "ink"), "Caveats: MM-Fit has no form labels, so its reps are taken as correct, and the faults are synthetic."] }], { s: 12, c: "muted" }),
      // The pilot
      B(MX, py, CW, ph, { fill: "slate", r: 0.09 }),
      T(MX + 0.3, py + 0.1, 2.9, 0.84, "180 of 180", { s: 34, b: true, c: "lime", head: true, valign: "middle" }),
      T(MX + 3.3, py + 0.12, CW - 3.6, 0.52, [{ r: [b("reps counted on our own wearable. "), "Curl, press and raise, three sets of ten each, both arms: every rep was counted with the wrist gate deciding when the camera is analyzed."] }], { s: 14, c: "white", valign: "middle" }),
      T(MX + 3.3, py + 0.69, CW - 3.6, 0.26, "Pilot with one person (a developer); recorded takes replayed with the 2 s frame buffer. Testing with more people is the next step.", { s: 11, c: "dim" }),
      ...strip([1, 3]),
    ],
    notes: notes(SLOT(4) + " (technical)", "1:15", [
      "Left: recognizing which exercise is being done. This was an offline test with a random forest; in the live system you choose the exercise in the app. New people are fine: 0.950. A new sensor position is not: trained on RecoFit, where the sensor is on the forearm, and tested on MM-Fit, where it is on the wrist, it falls to 0.333. So automatic recognition is a next step, with data from our own sensor.",
      "That result is why the model on the wearable was trained on both datasets with rotation augmentation: our wearable is a third position.",
      "And on our own wearable the gate works. In our pilot, every rep of the curl, press and raise takes was counted with the wrist gate deciding when the camera is analyzed: 180 of 180, counting both arms (90 repetitions done). Say once, plainly: this is a pilot with one person, who is also a developer, and the recorded takes were replayed with the 2-second frame buffer. Testing with more people is the next step.",
      "Middle: counting reps from pose is accurate for three of four exercises. Press loses about one rep per set.",
      "Right: the form rules are not our main contribution. We wrote them from anatomy, without an expert and without labelled faults, to show the pipeline can give feedback. We tested 2,320 MM-Fit repetitions, then the same repetitions with artificial faults added. A rule 'works' if it passes at least 90% of the unmodified reps and catches at least 90% of the fault. With textbook thresholds, 1 of 11 works. With thresholds calibrated on other people, 6 of 11 work (7 of 11 if calibrated on the same people, which is the optimistic number). That is enough to give useful cues.",
      "Keep both caveats: MM-Fit has no form labels, so its reps are taken as correct; and the faults are synthetic, so a detection shows the rule responds to that change, not that it catches faults as people really make them.",
      "If asked about squats: with the dumbbells held at the chest the wrist hardly moves and the gate stayed closed (slide 12).",
      "If asked about the pilot's fault sets: every rule fired on its deliberate fault, but the press and raise rules also cue on clean reps, because only the curl rules have webcam thresholds and those are provisional. That is not rule accuracy.",
    ], "reports/loso_rf_exercise_mmfit.md (0.950); reports/transfer_rf_exercise_recofit-to-mmfit.md (0.333); reports/baseline_repcount.md (wrist peaks); reports/rules_validation.md (pose counting); reports/rules_heldout.md (1, 6 and 7 of 11; both caveats). PILOT (interim source): docs/STATUS.md entry '2026-12-05 — Pilot day, Part 5', rows 'recorded gate, 2 s buffer' (curl, press, raise: 30 / 30 in the sets, left / right arm); to be replaced by reports/gating_pilot.md."),
  });
}

// 10. Result 3: gated vs always-on -------------------------------------------------------
{
  const bars = { labels: ["Always on", "Gate", "Gate + 2 s buffer"], colors: ["muted", "lime", "green"], pct: true, max: 1.1, ticks: [0, 0.5, 1] };
  SLIDES.push({
    layout: "LIGHT", section: "Results", title: "Gated: 97.3% of the reps on 59.3% of the frames",
    items: [
      TB(MX, 1.8, [2.5, 0.98, 0.98, 0.98, 0.98, 0.98], [
        ["Whole MM-Fit workouts, people the gate never saw", "Frames analyzed", "Reps kept", "Same feedback", "Count error per set", "Counts outside sets"],
        ["Always-on camera (baseline)", "100%", "reference", "reference", "0.42", "430"],
        ["CNN gate, no frame buffer", "54.6%", "93.6%", "97.5%", "0.91", "175"],
        [b("CNN gate + 2 s frame buffer"), b("59.3%"), b("97.3%"), b("97.9%"), b("0.57"), b("200")],
      ], { s: 12.5, rowH: [0.74, 0.4, 0.4, 0.4], align: ["left", "center", "center", "center", "center", "center"] }),
      T(MX, 3.8, 7.4, 0.42, "“Reps kept”: always-on’s reps that the gated run also counts. 81 exercise blocks from 21 workouts, 10 people, 5.1 hours. Gate models trained without the test people (5 folds). The 2 s buffer is what the live app runs.", { s: 11.5, c: "muted" }),
      T(MX, 4.36, 7.4, 1.6, [
        { r: [b("Without the buffer the gate loses 151 of 2,342 reps (6.4%). "), "88 of them are the first rep of a set: that is what the buffer is for."], bullet: true, after: 6 },
        { r: [b("With the 2 s buffer it loses 64 (2.7%), "), "gives the same feedback on 97.9% of the reps, and makes fewer than half as many counts between sets as always-on."], bullet: true, after: 6 },
        { r: [b("Room to improve: "), "an ideal gate would need about 31% of the frames, and the count error per set is 0.57 against 0.42."], bullet: true },
      ], { s: 13.5 }),
      BAR(8.3, 1.75, 4.43, 2.05, { ...bars, title: "Camera frames analyzed", series: "Frames analyzed", values: [1, 0.546, 0.593] }),
      BAR(8.3, 3.9, 4.43, 2.05, { ...bars, title: "Reps kept", series: "Reps kept", values: [1, 0.936, 0.973] }),
      card(MX, 6.06, CW, 0.7),
      T(MX + 0.25, 6.09, CW - 0.5, 0.36, [{ r: [b("On our own wearable: "), "180 of 180 reps counted on 71 to 73% of the frames, with 10 counts between sets against 26 for always-on."] }], { s: 13, valign: "middle" }),
      T(MX + 0.25, 6.44, CW - 0.5, 0.26, "Pilot with one person (a developer): curl, press and raise takes, replayed with the 2 s frame buffer.", { s: 10.5, c: "muted" }),
      ...strip([1, 2]),
    ],
    notes: notes(SLOT(4) + " (technical)", "1:00", [
      "This is the direct test of our starting question, on whole workouts with rest and transitions, and with every gate judged on people it never saw. Only 28.3% of these frames are inside a labelled set.",
      "With the gate alone, the system analyzes 54.6% of the frames but loses 6.4% of the reps. More than half of the lost reps (88 of 151) are the first rep of a set: the gate needs a moment of movement before it opens.",
      "So we added a frame buffer on the laptop: it keeps the last two seconds of camera frames while the gate is closed and analyzes them first when it opens. With the 2-second buffer, which is what the live app runs, the gated system keeps 97.3% of always-on's reps, gives the same feedback on 97.9% of them, and analyzes 59.3% of the frames.",
      "It also counts fewer than half as many reps between sets (200 against 430). Always-on is not a gold standard: it counts people picking up and putting down the weights.",
      "Room to improve, say it plainly: against the labelled counts the error per set is 0.57 reps, against 0.42 for always-on. An ideal gate would need about 31% of the frames with the same buffer; the gap is the CNN's false openings.",
      "On our own wearable the result points the same way. In our pilot, every rep of the curl, press and raise takes was counted (180 of 180, both arms) on 71 to 73% of the frames, with 10 counts between sets against 26 for always-on. Say once: one person, who is also a developer, and the takes were replayed with the 2-second buffer.",
      "Limits to say if asked: this is a replay of MM-Fit's stored pose, so it measures frames, not processor time; ten people in one lab with a smartwatch, not our wearable; the buffer's cost in the live app is not measured.",
      "If asked about a longer buffer: we also tested 4 seconds. It kept slightly more reps on more frames, but it makes the live video lag, so the app runs 2 seconds and these are the 2-second results.",
      "Never quote the cnn_deployed row of the report as a result: that model was trained on most of these people.",
    ], "reports/gating_heldout.md: table 'All sessions, firmware constants' (rows always_on and cnn_int8 held out; labels 28.20) and table 'Operating points' (cnn_int8, held out, on_windows 2, hold_s 6, preroll_s 2: frames 59.30, reps 97.30, missed 64, feedback 97.90, count error 0.57, outside 200; labels with preroll_s 2: frames 30.80). The charts repeat the table's first two columns. Processor cost per frame: reports/pose_cost.md. 2 s in the live app: docs/DECISIONS.md ADR-0047. PILOT (interim source): docs/STATUS.md entry '2026-12-05 — Pilot day, Part 5', rows 'pose on every frame' and 'recorded gate, 2 s buffer'; to be replaced by reports/gating_pilot.md."),
  });
}

// 11. Conclusions ------------------------------------------------------------------------
{
  const proofs = [
    ["WORKS ON PEOPLE IT NEVER SAW", "0.83 vs 0.67", "macro-F1 of the gate on the wearable against the simple baseline"],
    ["RUNS ON A $35 WEARABLE", "13.4 ms", "per decision, in a 16.8 KB model on a microcontroller"],
    ["SAVES CAMERA WORK", "97.3%", "of the reps kept while analyzing 59.3% of the camera frames, on whole workouts of new people"],
    ["WORKS ON OUR OWN WEARABLE", "180 of 180", "reps counted in our pilot: curl, press and raise (one person so far)"],
  ];
  const items = [];
  const pw = (CW - 0.25) / 2, phh = 1.5;
  proofs.forEach(([label, big, text], i) => {
    const x = MX + (i % 2) * (pw + 0.25), y = 1.75 + Math.floor(i / 2) * (phh + 0.18);
    items.push(B(x, y, pw, phh, { fill: "slate", r: 0.09 }));
    items.push(T(x + 0.25, y + 0.18, pw - 0.5, 0.26, label, { s: 12, b: true, c: "lime" }));
    items.push(T(x + 0.25, y + 0.55, 2.75, 0.78, big, { s: 30, b: true, c: "white", head: true, valign: "middle" }));
    items.push(T(x + 3.05, y + 0.55, pw - 3.3, 0.78, text, { s: 13, c: "dim", valign: "middle" }));
  });
  SLIDES.push({
    layout: "DARK", section: "Conclusions", title: "An affordable form coach can be built: we built one",
    items: [
      ...items,
      T(MX, 5.15, CW, 0.4, "Complete, open and reproducible: data pipeline, three gate models, firmware, five wearables and a live app", { s: 15, b: true, c: "lime" }),
      T(MX, 5.78, CW, 0.28, "NOT A PRODUCT YET. WHAT COMES NEXT", { s: 12, b: true, c: "dim" }),
      T(MX, 6.08, CW, 0.72, "Testing with more people on our own wearable  ·  squats with the weights held at the chest  ·  rule thresholds for each camera, reviewed by an expert  ·  recognizing the exercise automatically", { s: 13.5, c: "dim" }),
    ],
    notes: notes(SLOT(5), "0:50", [
      "We set out to show that form feedback can be built from cheap consumer hardware: a wearable that costs about $35 in parts, and a webcam. We built it, and it works.",
      "The gate works on people it never saw: 0.83 on the wearable against 0.67 for the simple baseline.",
      "It runs on the wearable: one decision takes 13.4 ms in a 16.8 KB model.",
      "It saves camera work: on whole workouts of new people, the gated system keeps 97.3% of the reps while analyzing 59.3% of the frames.",
      "And it works on our own wearable: in our pilot, every rep of curl, press and raise was counted, 180 of 180. That is one person so far, who is also a developer.",
      "The form rules are a first set, written without an expert: 6 of 11 work on new people, which is enough to give useful cues.",
      "It is not a product yet. What comes next: testing with more people, squats with the weights held at the chest, rule thresholds for each camera with an expert's review, and recognizing the exercise automatically.",
      "Everything is in a public repository, and one command regenerates every table we showed.",
    ], "Slides 8 to 10 and their sources: 0.832 and 0.668 (reports/loso_cnn-int8_active_recofit.md, reports/loso_energy_active_recofit_5fold.md); 13.40 ms (reports/device.md); 16,760 bytes (reports/gate_cnn_export.md); 97.30 and 59.30 (reports/gating_heldout.md, 'Operating points', cnn_int8 held out with preroll_s 2). $35: Robert's estimate of 2026-12-06 from the prices paid for the parts. PILOT (interim source): docs/STATUS.md entry '2026-12-05 — Pilot day, Part 5'."),
  });
}

// 12. Uses, limits, next -----------------------------------------------------------------
{
  const lx = MX, lw = 6.25, rx = MX + lw + 0.25, rw = CW - lw - 0.25;
  const block = (x, y, w, h, head, body, o = {}) => [
    card(x, y, w, h),
    T(x + 0.28, y + 0.18, w - 0.56, 0.32, head, { s: 16, b: true, head: true, c: o.c || "ink" }),
    T(x + 0.28, y + 0.58, w - 0.56, h - 0.7, body, { s: o.s || 13.5 }),
  ];
  SLIDES.push({
    layout: "LIGHT", section: "Conclusions", title: "Uses, limits and next steps",
    items: [
      ...block(lx, 1.8, lw, 4.75, "Limits", [
        { r: ["Only 10 people have pose data, and no public sensor matches ours"], bullet: true, after: 8 },
        { r: ["Live testing so far is a pilot with one person (a developer); a study with more people comes next"], bullet: true, after: 8 },
        { r: ["Squat: with the dumbbells held at the chest the wrist hardly moves, and the gate stayed closed"], bullet: true, after: 8 },
        { r: ["Rule thresholds must be set for each camera and pose model; only curl has webcam thresholds, and they are provisional"], bullet: true, after: 8 },
        { r: ["No real fault labels: rule tests use synthetic faults on reps taken as correct"], bullet: true, after: 8 },
        { r: ["The frame buffer is evaluated in replay; its cost in the live app is not measured"], bullet: true, after: 8 },
        { r: ["Four exercises, one front camera"], bullet: true },
      ], { c: "red", s: 14.5 }),
      ...block(rx, 1.8, rw, 1.45, "Uses", "Home strength training · range-of-motion tracking between physical-therapy visits · any camera that should run only when needed", { c: "green", s: 13 }),
      ...block(rx, 3.45, rw, 1.45, "Privacy and safety", "The camera is analyzed less of the time · team video never leaves its owner's laptop · a training aid, not a medical device", { s: 13 }),
      ...block(rx, 5.1, rw, 1.45, "Next", "A learned fault classifier, if labelled data appears · personal calibration from a few of a user's reps · more exercises and camera angles", { c: "green", s: 13 }),
    ],
    notes: notes(SLOT(5), "0:40", [
      "The pattern is wider than fitness: a cheap always-on sensor that wakes an expensive model saves energy and limits recording.",
      "The main limits are data and labels. Nobody has published labelled form faults for these exercises, so our fault tests use artificial faults that may not look like real ones.",
      "Our live testing so far is a pilot with one person, who is also a developer. It worked for curl, press and raise, and it showed one clear limit: in a squat with the dumbbells held at the chest the wrist hardly moves, so the gate stayed closed (1 of 10 squats counted in that set). With the dumbbells at the sides it worked (9 and 11 counted for 10 and 10).",
      "Rule thresholds have to be set for each camera and pose model. Only the curl rules have webcam thresholds, and those are provisional.",
      "FormCoach is a training aid, not a medical device, and its messages are cautious on purpose, because wrong feedback could teach a wrong movement.",
      "Close with the hand-off: 'That is the system on paper. Here it is running.'",
    ], "docs/report/draft.md sections 7.5 (limits of the gating result), 8 and 9. PILOT (interim source): docs/STATUS.md entries of 2026-12-05 (squat takes); reports/transfer.md does not exist yet, so transfer to our sensor stays a limitation."),
  });
}

// 13. Live demo --------------------------------------------------------------------------
{
  const sx = 8.25, steps = [
    "Standing still: the gate is closed and the camera is not analyzed",
    "Five curls: the gate opens in about a second and every rep is counted",
    "A deliberate fault: one cue on screen",
    "Weights down: about six seconds later the gate closes",
  ];
  const items = [];
  steps.forEach((s, i) => {
    const y = 2.25 + i * 0.95;
    items.push(...disc(sx, y + 0.1, 0.5, String(i + 1), { fill: "lime", c: "ink" }));
    items.push(T(sx + 0.7, y, W - MX - sx - 0.7, 0.7, s, { s: 15, c: "white", valign: "middle" }));
  });
  SLIDES.push({
    layout: "DARK", section: "Demo", title: "Live demo",
    items: [
      I(MX, 1.75, 7.2, 4.261, "coach", "The FormCoach coach page during a curl set"),
      T(MX, 6.08, 7.2, 0.26, "The coach page in a practice session (this screenshot was taken without the watch connected)", { s: 11, c: "dim" }),
      T(sx, 1.78, 4.4, 0.3, "WHAT YOU WILL SEE", { s: 12, b: true, c: "lime" }),
      ...items,
      T(sx, 6.08, W - MX - sx, 0.5, "The wearable and the FormCoach coach page, running live. Three minutes.", { s: 13, c: "dim" }),
    ],
    notes: [
      "DEMO: 3:00, hard stop, even mid-rep. Extra requests from the audience go to the question period.",
      "LIFTER: [name to be assigned]   NARRATOR: [name to be assigned]   TIMEKEEPER: [name to be assigned], calls time at 2:45.",
      "",
      "BEFORE THE TALK BEGINS (not during the demo):",
      "- Laptop plugged in. Start the Bench: uv run formcoach bench --camera 0 --exercise curl --video-width 1280",
      "- Connect the kit. Check that Frame buffer > Length reads 2.0 s, then set the two curl limits of docs/pilot-day.md Part 7 again (they are demo settings, chosen on Robert's own takes, not results).",
      "- The lifter does ONE WARM-UP CURL after the Bench starts: the counter learns the range of motion on the first rep after a reset. Do not press Reset counters after it (a reset makes the counter learn again; if someone does press it, do another warm-up curl). Leave the coach page open.",
      "",
      "SCRIPT:",
      "0:00  Lifter holds up the wrist. Narrator: 'This is the wearable: a small board, a motion sensor and a battery, about $35 in parts.' Screen: coach page, already connected.",
      "0:20  Lifter stands still, then takes one step. Narrator: 'Nothing is happening, so the gate is closed and the camera is not being analyzed.'",
      "0:40  Five clean curls. Narrator: 'The wrist model sees exercise, the gate opens within about a second, and each rep is counted from the camera.'",
      "1:30  Two or three reps with the fault. Narrator: 'Now a fault.' Name it. Planned fault: partial range (stop when the forearm is horizontal), done SLOWLY. The final choice is made at the rehearsal.",
      "2:10  Lifter puts the weights down. Narrator: 'Six seconds of idle and the gate closes again.'",
      "2:30  Narrator: 'That is FormCoach. We're happy to take questions.'",
      "",
      "IF THE KIT DOES NOT CONNECT WITHIN 20 SECONDS: play the backup video and narrate over it with the same script. (Backup video: not confirmed to exist yet; it is recorded at the rehearsal.)",
      "",
      "SOURCE: docs/slides/outline.md section 6; docs/pilot-day.md Part 7 and its last section; docs/DECISIONS.md ADR-0047.",
    ].join("\n"),
  });
}

// 14. Sources ----------------------------------------------------------------------------
{
  const refs = [
    "Bazarevsky, V., Grishchenko, I., Raveendran, K., Zhu, T., Zhang, F., & Grundmann, M. (2020). BlazePose: On-device real-time body pose tracking (arXiv:2006.10204). arXiv. https://doi.org/10.48550/arXiv.2006.10204",
    "Bian, S., & Lukowicz, P. (2025). RecGym: Gym workouts recognition dataset with IMU and capacitive sensor [Data set]. UCI Machine Learning Repository. https://doi.org/10.24432/C5PW4K",
    "David, R., Duke, J., Jain, A., Janapa Reddi, V., Jeffries, N., Li, J., Kreeger, N., Nappier, I., Natraj, M., Wang, T., Warden, P., & Rhodes, R. (2021). TensorFlow Lite Micro: Embedded machine learning for TinyML systems. Proceedings of Machine Learning and Systems, 3, 800–811.",
    "Jacob, B., Kligys, S., Chen, B., Zhu, M., Tang, M., Howard, A., Adam, H., & Kalenichenko, D. (2018). Quantization and training of neural networks for efficient integer-arithmetic-only inference. In Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (pp. 2704–2713). https://doi.org/10.1109/CVPR.2018.00286",
    "Morris, D., Saponas, T. S., Guillory, A., & Kelner, I. (2014). RecoFit: Using a wearable sensor to find, recognize, and count repetitive exercises. In Proceedings of the SIGCHI Conference on Human Factors in Computing Systems (pp. 3225–3234). ACM. https://doi.org/10.1145/2556288.2557116",
    "Parmar, P., Gharat, A., & Rhodin, H. (2022). Domain knowledge-informed self-supervised representations for workout form assessment. In Computer Vision – ECCV 2022 (pp. 105–123). Springer. https://doi.org/10.1007/978-3-031-19839-7_7",
    "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., … Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.",
    "Strömbäck, D., Huang, S., & Radu, V. (2020). MM-Fit: Multimodal deep learning for automatic exercise logging across sensing devices. Proceedings of the ACM on Interactive, Mobile, Wearable and Ubiquitous Technologies, 4(4), 1–22. https://doi.org/10.1145/3432701",
  ];
  const colW = (CW - 0.4) / 2;
  const col = (list) => list.map((r, i) => ({ r: [r], after: i < list.length - 1 ? 9 : 0 }));
  SLIDES.push({
    layout: "LIGHT", section: "Sources and backup", title: "Sources",
    items: [
      T(MX, 1.8, colW, 3.9, col(refs.slice(0, 4)), { s: 11.5 }),
      T(MX + colW + 0.4, 1.8, colW, 3.9, col(refs.slice(4)), { s: 11.5 }),
      card(MX, 5.85, CW, 0.8),
      T(MX + 0.3, 5.85, CW - 0.6, 0.8, [{ r: [b("Code, firmware, data pipeline and every table and figure: "), "https://github.com/nthPerson/BDA696_Group_Project"] }], { s: 14, valign: "middle" }),
    ],
    notes: "Not presented. Shown only if someone asks for a source.\n\nSOURCE: docs/report/draft-short.md section 11 (APA 7), the same list as the report.",
  });
}

// 15. Backup: the pilot ------------------------------------------------------------------
{
  SLIDES.push({
    layout: "LIGHT", section: "Sources and backup", title: "Backup: pilot on our own wearable",
    items: [
      T(MX, 1.72, CW, 0.4, "One person (a developer), one evening, one wearable (kit K5). The takes are replayed with the wearable’s recorded gate and the 2 s frame buffer; the sets were marked by hand.", { s: 12, c: "muted", valign: "middle" }),
      TB(MX, 2.2, [3.93, 1.75, 1.3, 1.75, 1.3, 2.1], [
        ["Block take: three sets of ten, about 30 s rest (reps counted, left / right arm)", "Pose on every frame: in the sets", "in the rests", "Gate + 2 s buffer: in the sets", "in the rests", "Frames analyzed with the gate"],
        [b("Curl"), "30 / 30", "7", b("30 / 30", "green"), "0", "71%"],
        [b("Press"), "30 / 30", "11", b("30 / 30", "green"), "7", "72%"],
        [b("Raise"), "30 / 30", "8", b("30 / 30", "green"), "3", "73%"],
        [[b("Squat"), ", dumbbells at the chest, laptop on battery at 16 frames/s"], "27 of 30", "0", "10 of 30", "0", "46%"],
      ], { s: 11.5, rowH: [0.5, 0.3, 0.3, 0.3, 0.5], align: ["left", "center", "center", "center", "center", "center"] }),
      TB(MX, 4.3, [3.93, 8.2], [
        [b("Curl, press and raise together"), "180 of 180 reps counted with the gate; 10 counts in the rests, against 26 with pose on every frame"],
        [b("Squat, second take (frame buffer off)"), "Dumbbells at the chest: 1 of 10 counted with the gate, 10 with pose on every frame. At the sides: 9 and 11 for 10 and 10 done (10 and 12 with pose on every frame)"],
        [b("Link"), "50.0 Hz and 0 dropped samples in every take"],
        [b("Cue delay, rep end to cue on screen"), "median 47 ms, largest 63 ms, over 148 cues"],
        [b("Idle take: 126 s of walking, drinking, typing"), "the gate opened 3 times, 34 s in all"],
        [b("Fault sets"), "Every rule fired on its deliberate fault (curl partial range 13 of 17 counted reps, press no lockout 15 of 15, raise bent elbow 20 of 20, squat shallow 4 of 4). But the press and raise rules also cue on clean reps: this is not rule accuracy."],
      ], { s: 11.5, rowH: [0.3, 0.5, 0.3, 0.3, 0.3, 0.5], head: false }),
      cite("Interim source: docs/STATUS.md, entries of 2026-12-05, in the project repository.", 6.66),
    ],
    notes: [
      "BACKUP SLIDE. Not presented; for the question 'Does it work on your own wearable?'.",
      "",
      "Say once, plainly: this is a pilot with one person, who is also a developer. Formal testing with more people is the next step.",
      "",
      "- Curl, press, raise: every rep was counted with the gate and the 2-second frame buffer, 180 of 180 counting both arms, on 71 to 73% of the frames.",
      "- With pose on every frame the counter also counts movement in the rests (picking the weights up, putting them down): 26 such counts over the three takes. With the gate and the buffer there are 10.",
      "- Why the buffer: without it the gate missed the first curl of each set (27 of 30 per arm). The 2-second buffer gave them back. In press it also brings back the lift to the start position as a counted rep, which is why press has 7 counts in the rests.",
      "- Squat is a limit of a wrist sensor: with the dumbbells held at the chest the wrist hardly moves and the gate stayed closed. With them at the sides it worked.",
      "- Fault sets: every rule fired on its deliberate fault, but the press and raise rules also cue on clean reps, because only the curl rules have webcam thresholds, and those are provisional. Do not present this as rule accuracy.",
      "- Not available: how accurate the public-data models are on our sensor, as a number.",
      "",
      "SOURCE (interim): docs/STATUS.md, entries '2026-12-05 — Pilot day, Part 5' (table rows 'pose on every frame' and 'recorded gate, 2 s buffer') and 'Part 6 read' (second squat take, fault sets, idle take). These numbers come from replays of the takes with the sets marked by hand; the takes themselves were recorded with the buffer off. Replace this slide's two tables, and the pilot lines on slides 9, 10, 11 and 12, when reports/gating_pilot.md, reports/latency.md and reports/transfer.md exist.",
    ].join("\n"),
  });
}

// ---------------------------------------------------------------------------------------
// Normalising the specification
// ---------------------------------------------------------------------------------------

function normRuns(r) {
  return (Array.isArray(r) ? r : [r]).map((x) => (typeof x === "string" ? { t: x } : x));
}
function normParas(paras) {
  const list = Array.isArray(paras) ? paras : [paras];
  return list.map((p) => (typeof p === "string" ? { r: [{ t: p }] } : { ...p, r: normRuns(p.r) }));
}
function normCell(c) {
  if (typeof c === "string") return [{ t: c }];
  if (Array.isArray(c)) return normRuns(c);
  return [c];
}
const LINE_PT = 0.75;

// ---------------------------------------------------------------------------------------
// Renderer 1: pptxgenjs
// ---------------------------------------------------------------------------------------

const TITLE_BOX = { x: MX, y: 0.42, w: CW, h: 1.12 };

async function buildPptx() {
  const pres = new PptxGenJS();
  pres.layout = "LAYOUT_WIDE";
  pres.title = "FormCoach: final presentation";
  pres.author = "FormCoach group, BDA 696";
  pres.company = "San Diego State University";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const pc = (key) => (SCHEME[key] ? C[SCHEME[key]] : HEX[key]);

  const titlePh = (color, extra = {}) => ({
    placeholder: {
      options: { name: "title", type: "title", ...TITLE_BOX, fontSize: 30, bold: true, color, align: "left", valign: "bottom", margin: 0, ...extra },
      text: "",
    },
  });
  const num = (color) => ({ x: W - MX - 0.6, y: 6.93, w: 0.6, h: 0.28, fontSize: 10, color, align: "right" });
  pres.defineSlideMaster({ title: "LIGHT", background: { color: HEX.white }, objects: [titlePh(C.text1)], slideNumber: num(HEX.muted) });
  pres.defineSlideMaster({ title: "DARK", background: { color: HEX.ink }, objects: [titlePh(C.background1)], slideNumber: num(HEX.dim) });
  pres.defineSlideMaster({
    title: "TITLE", background: { color: HEX.ink },
    objects: [titlePh(C.background1, { x: MX, y: 1.7, w: 6.6, h: 1.5, fontSize: 60 })],
  });

  let section = null;
  SLIDES.forEach((spec, idx) => {
    if (spec.section !== section) {
      section = spec.section;
      pres.addSection({ title: section });
    }
    const slide = pres.addSlide({ masterName: spec.layout, sectionTitle: section });
    slide.addText(spec.title, { placeholder: "title" });
    let n = 0;
    const name = (kind) => `s${idx + 1}-${kind}-${++n}`;
    for (const it of spec.items) {
      if (it.k === "text") {
        const o = it.o;
        const paras = normParas(it.paras);
        const arr = [];
        paras.forEach((p, pi) => {
          p.r.forEach((r, ri) => {
            const ro = {};
            if (r.b !== undefined) ro.bold = r.b;
            if (r.i) ro.italic = true;
            if (r.c) ro.color = pc(r.c);
            if (r.s) ro.fontSize = r.s;
            if (ri === 0) {
              if (p.bullet) ro.bullet = { indent: 14 };
              if (p.after !== undefined) ro.paraSpaceAfter = p.after;
            }
            if (ri === p.r.length - 1 && pi < paras.length - 1) ro.breakLine = true;
            arr.push({ text: r.t, options: ro });
          });
        });
        const opts = {
          x: it.x, y: it.y, w: it.w, h: it.h, margin: 0, isTextBox: true, fit: "none",
          fontSize: o.s || 16, bold: !!o.b, italic: !!o.i, color: pc(o.c || "ink"),
          align: o.align || "left", valign: o.valign || "top", objectName: name("text"),
        };
        if (o.head) opts.fontFace = "+mj-lt";
        slide.addText(arr, opts);
      } else if (it.k === "box") {
        const o = it.o;
        const opts = { x: it.x, y: it.y, w: it.w, h: it.h, fill: { color: pc(o.fill || "panel") }, objectName: name("box") };
        opts.line = o.line ? { color: pc(o.line), width: o.lw || LINE_PT } : { type: "none" };
        if (o.r) opts.rectRadius = Math.min(o.r, Math.min(it.w, it.h) / 2);
        slide.addShape(o.r ? pres.ShapeType.roundRect : pres.ShapeType.rect, opts);
      } else if (it.k === "arrow") {
        slide.addShape(pres.ShapeType.line, {
          x: it.x, y: it.y, w: it.w, h: 0, line: { color: HEX.muted, width: 1.25, endArrowType: "triangle" }, objectName: name("arrow"),
        });
      } else if (it.k === "img") {
        slide.addImage({ data: IMG[it.key], x: it.x, y: it.y, w: it.w, h: it.h, altText: it.alt || "", objectName: name("picture") });
      } else if (it.k === "table") {
        const o = it.o;
        const rows = it.rows.map((row, ri) =>
          row.map((cell, ci) => {
            const runs = normCell(cell);
            const head = ri === 0 && o.head !== false;
            const text = runs.map((r) => {
              const ro = {};
              if (r.b !== undefined || head) ro.bold = head ? true : r.b;
              if (r.c) ro.color = pc(r.c);
              return { text: r.t, options: ro };
            });
            const options = {
              align: (o.align && o.align[ci]) || "left", valign: "middle",
              border: [{ type: "none" }, { type: "none" }, { type: "solid", pt: LINE_PT, color: HEX.rule }, { type: "none" }],
            };
            if (head) options.fill = { color: pc("panel") };
            else if (o.fill) options.fill = { color: pc(o.fill) };
            return { text, options };
          })
        );
        slide.addTable(rows, {
          x: it.x, y: it.y, w: it.colW.reduce((a, c) => a + c, 0), colW: it.colW,
          rowH: Array.isArray(o.rowH) ? o.rowH : it.rows.map(() => o.rowH || 0.4),
          fontSize: o.s || 13, color: pc("ink"), objectName: name("table"),
        });
      } else if (it.k === "bar") {
        const o = it.o;
        slide.addChart(pres.ChartType.bar, [{ name: o.series || "Macro-F1", labels: o.labels, values: o.values }], {
          x: it.x, y: it.y, w: it.w, h: it.h, barDir: "col", barGapWidthPct: 60,
          chartColors: o.colors.map((c) => HEX[c]),
          showTitle: true, title: o.title, titleFontSize: 13, titleFontFace: "+mn-lt", titleColor: HEX.ink,
          showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: o.pct ? "0.0%" : "0.000",
          dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: HEX.ink,
          catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: HEX.muted,
          valAxisLabelFontSize: 11, valAxisLabelFontFace: "+mn-lt", valAxisLabelColor: HEX.muted,
          valAxisMinVal: 0, valAxisMaxVal: o.max || 1, valAxisMajorUnit: o.ticks ? o.ticks[1] - o.ticks[0] : 0.25, valAxisLabelFormatCode: o.pct ? "0%" : "0.00",
          valGridLine: { color: HEX.rule, size: 0.75 }, catGridLine: { style: "none" },
          showLegend: false, objectName: name("chart"),
        });
      }
    }
    slide.addNotes(spec.notes);
  });

  await pres.writeFile({ fileName: PPTX_PATH });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(PPTX_PATH, THEME);
  } else {
    console.warn("APPLY_THEME not set: the deck's theme keeps Office's stock colours (scheme colours will look wrong).");
  }
  console.log("wrote " + path.relative(ROOT, PPTX_PATH));
}

// ---------------------------------------------------------------------------------------
// Renderer 2: HTML, printed to PDF by Chromium
// ---------------------------------------------------------------------------------------

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const hx = (key) => "#" + HEX[key];
const FONT_BODY = "Calibri, Carlito, sans-serif";
const FONT_HEAD = "Arial, Arimo, 'Liberation Sans', sans-serif";

function htmlRuns(runs) {
  return runs.map((r) => {
    const st = [];
    if (r.b !== undefined) st.push("font-weight:" + (r.b ? 700 : 400));
    if (r.i) st.push("font-style:italic");
    if (r.c) st.push("color:" + hx(r.c));
    if (r.s) st.push(`font-size:${r.s}pt`);
    return st.length ? `<span style="${st.join(";")}">${esc(r.t)}</span>` : esc(r.t);
  }).join("");
}

function htmlItem(it) {
  const pos = `left:${it.x}in;top:${it.y}in;width:${it.w}in;height:${it.h}in;`;
  if (it.k === "text") {
    const o = it.o;
    const just = { top: "flex-start", middle: "center", bottom: "flex-end" }[o.valign || "top"];
    const paras = normParas(it.paras).map((p) => {
      const st = [`margin:0 0 ${p.after || 0}pt 0`];
      if (p.bullet) st.push("padding-left:14pt", "text-indent:-14pt");
      const bullet = p.bullet ? '<span class="bu">•</span>' : "";
      return `<p style="${st.join(";")}">${bullet}${htmlRuns(p.r)}</p>`;
    }).join("");
    return `<div class="t" style="${pos}font-size:${o.s || 16}pt;font-weight:${o.b ? 700 : 400};${o.i ? "font-style:italic;" : ""}color:${hx(o.c || "ink")};text-align:${o.align || "left"};justify-content:${just};font-family:${o.head ? FONT_HEAD : FONT_BODY}">${paras}</div>`;
  }
  if (it.k === "box") {
    const o = it.o;
    const r = o.r ? Math.min(o.r, Math.min(it.w, it.h) / 2) : 0;
    const line = o.line ? `border:${o.lw || LINE_PT}pt solid ${hx(o.line)};box-sizing:border-box;` : "";
    return `<div class="b" style="${pos}background:${hx(o.fill || "panel")};border-radius:${r}in;${line}"></div>`;
  }
  if (it.k === "arrow") {
    return `<svg class="a" style="left:${it.x}in;top:${it.y - 0.06}in;width:${it.w}in;height:0.12in" viewBox="0 0 ${it.w * 100} 12" preserveAspectRatio="none"><line x1="0" y1="6" x2="${it.w * 100 - 7}" y2="6" stroke="${hx("muted")}" stroke-width="1.7"/><polygon points="${it.w * 100},6 ${it.w * 100 - 8},2 ${it.w * 100 - 8},10" fill="${hx("muted")}"/></svg>`;
  }
  if (it.k === "img") {
    return `<img class="i" style="${pos}" alt="${esc(it.alt || "")}" src="data:${IMG[it.key]}">`;
  }
  if (it.k === "table") {
    const o = it.o;
    const w = it.colW.reduce((a, c) => a + c, 0);
    const cols = it.colW.map((c) => `<col style="width:${c}in">`).join("");
    const body = it.rows.map((row, ri) => {
      const h = Array.isArray(o.rowH) ? o.rowH[ri] : o.rowH || 0.4;
      const head = ri === 0 && o.head !== false;
      const bg = head ? hx("panel") : o.fill ? hx(o.fill) : "transparent";
      const tds = row.map((cell, ci) => {
        const runs = normCell(cell).map((r) => (head ? { ...r, b: true } : r));
        return `<td style="text-align:${(o.align && o.align[ci]) || "left"};background:${bg}">${htmlRuns(runs)}</td>`;
      }).join("");
      return `<tr style="height:${h}in">${tds}</tr>`;
    }).join("");
    return `<table class="tb" style="left:${it.x}in;top:${it.y}in;width:${w}in;font-size:${o.s || 13}pt"><colgroup>${cols}</colgroup>${body}</table>`;
  }
  if (it.k === "bar") {
    const o = it.o;
    const VW = it.w * 100, VH = it.h * 100;
    const left = 44, right = 8, top = 44, bottom = 62;
    const pw = VW - left - right, ph = VH - top - bottom;
    const n = o.values.length, slot = pw / n, bw = slot * 0.62;
    let s = `<text x="${VW / 2}" y="20" text-anchor="middle" font-size="17.5" fill="${hx("ink")}">${esc(o.title)}</text>`;
    const max = o.max || 1;
    const fmtV = (v) => (o.pct ? (v * 100).toFixed(1) + "%" : v.toFixed(3));
    const fmtA = (v) => (o.pct ? Math.round(v * 100) + "%" : v.toFixed(2));
    for (const g of o.ticks || [0, 0.25, 0.5, 0.75, 1]) {
      const y = top + ph - (g / max) * ph;
      s += `<line x1="${left}" y1="${y}" x2="${VW - right}" y2="${y}" stroke="${hx("rule")}" stroke-width="1"/>`;
      s += `<text x="${left - 6}" y="${y + 5}" text-anchor="end" font-size="14.5" fill="${hx("muted")}">${fmtA(g)}</text>`;
    }
    o.values.forEach((v, i) => {
      const x = left + i * slot + (slot - bw) / 2, bh = (v / max) * ph, y = top + ph - bh;
      s += `<rect x="${x}" y="${y}" width="${bw}" height="${bh}" fill="${hx(o.colors[i])}"/>`;
      s += `<text x="${x + bw / 2}" y="${y - 6}" text-anchor="middle" font-size="16" fill="${hx("ink")}">${fmtV(v)}</text>`;
      const words = o.labels[i].split(" ");
      const lines = [];
      for (const wd of words) {
        if (lines.length && (lines[lines.length - 1] + " " + wd).length <= 14) lines[lines.length - 1] += " " + wd;
        else lines.push(wd);
      }
      lines.forEach((ln, li) => {
        s += `<text x="${x + bw / 2}" y="${top + ph + 19 + li * 17}" text-anchor="middle" font-size="14.5" fill="${hx("muted")}">${esc(ln)}</text>`;
      });
    });
    return `<svg class="a" style="${pos}font-family:${FONT_BODY}" viewBox="0 0 ${VW} ${VH}">${s}</svg>`;
  }
  return "";
}

function buildHtml() {
  const pages = SLIDES.map((spec, idx) => {
    const dark = spec.layout !== "LIGHT";
    const tb = spec.layout === "TITLE" ? { x: MX, y: 1.7, w: 6.6, h: 1.5, s: 60 } : { ...TITLE_BOX, s: 30 };
    const title = `<div class="t" style="left:${tb.x}in;top:${tb.y}in;width:${tb.w}in;height:${tb.h}in;font-size:${tb.s}pt;font-weight:700;color:${dark ? "#fff" : hx("ink")};justify-content:flex-end;font-family:${FONT_HEAD}"><p style="margin:0">${esc(spec.title)}</p></div>`;
    const number = spec.layout === "TITLE" ? "" : `<div class="t" style="left:${W - MX - 0.6}in;top:6.93in;width:0.6in;height:0.28in;font-size:10pt;color:${dark ? hx("dim") : hx("muted")};text-align:right;justify-content:center;font-family:${FONT_BODY}"><p style="margin:0">${idx + 1}</p></div>`;
    return `<section class="slide" style="background:${dark ? hx("ink") : "#fff"}">${title}${spec.items.map(htmlItem).join("")}${number}</section>`;
  }).join("\n");
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>FormCoach: final presentation</title><style>
@page { size: ${W}in ${H}in; margin: 0; }
html, body { margin: 0; padding: 0; background: #fff; }
.slide { position: relative; width: ${W}in; height: ${H}in; overflow: hidden; page-break-after: always; break-after: page; }
.slide > * { position: absolute; box-sizing: border-box; }
.t { display: flex; flex-direction: column; line-height: normal; overflow: visible; }
.t p { width: 100%; box-sizing: border-box; }
.bu { display: inline-block; width: 14pt; text-indent: 0; }
.i { object-fit: fill; }
.tb { border-collapse: collapse; table-layout: fixed; font-family: ${FONT_BODY}; color: ${hx("ink")}; line-height: normal; }
.tb td { padding: 0.05in 0.1in; vertical-align: middle; border-bottom: ${LINE_PT}pt solid ${hx("rule")}; overflow-wrap: break-word; }
</style></head><body>
${pages}
</body></html>`;
}

async function buildPdf(html) {
  fs.mkdirSync(TMP, { recursive: true });
  const htmlPath = path.join(TMP, NAME + ".html");
  fs.writeFileSync(htmlPath, html);
  console.log("wrote " + htmlPath);
  let playwright;
  try {
    playwright = require(process.env.PLAYWRIGHT || "playwright");
  } catch {
    console.warn("Playwright not found (set PLAYWRIGHT=/path/to/node_modules/playwright): no PDF written.");
    return;
  }
  const browser = await playwright.chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  await page.goto("file://" + htmlPath);
  await page.evaluate(() => document.fonts.ready);
  // Overflow check: any text box or table taller than the box it was given.
  const overflow = await page.evaluate(() => {
    const out = [];
    document.querySelectorAll(".slide").forEach((s, i) => {
      s.querySelectorAll(".t").forEach((t) => {
        const inner = Array.from(t.children).reduce((a, c) => a + c.getBoundingClientRect().height, 0);
        const box = t.getBoundingClientRect();
        if (inner > box.height + 1.5) out.push(`slide ${i + 1}: text needs ${(inner / 96).toFixed(2)} in, box is ${(box.height / 96).toFixed(2)} in: "${t.textContent.slice(0, 60)}"`);
        const widest = Array.from(t.querySelectorAll("p")).reduce((a, p) => Math.max(a, p.scrollWidth), 0);
        if (widest > box.width + 1.5) out.push(`slide ${i + 1}: text wider than its box: "${t.textContent.slice(0, 60)}"`);
      });
      s.querySelectorAll(".tb tr").forEach((tr) => {
        const want = parseFloat(tr.style.height) * 96;
        const got = tr.getBoundingClientRect().height;
        if (got > want + 1.5) out.push(`slide ${i + 1}: table row grew to ${(got / 96).toFixed(2)} in (set ${(want / 96).toFixed(2)}): "${tr.textContent.slice(0, 50)}"`);
      });
    });
    return out;
  });
  if (overflow.length) console.warn("OVERFLOW:\n  " + overflow.join("\n  "));
  else console.log("overflow check: every text box and table row fits");
  await page.pdf({ path: PDF_PATH, width: W + "in", height: H + "in", printBackground: true, margin: { top: 0, right: 0, bottom: 0, left: 0 } });
  console.log("wrote " + path.relative(ROOT, PDF_PATH));
  const slides = await page.$$(".slide");
  for (let i = 0; i < slides.length; i++) {
    await slides[i].screenshot({ path: path.join(TMP, `slide-${String(i + 1).padStart(2, "0")}.png`) });
  }
  console.log(`wrote ${slides.length} slide previews to ${TMP}`);
  await browser.close();
}

function writeNotes() {
  const out = [
    "# Speaker notes",
    "",
    "_Generated by `docs/slides/build_deck.js` from the same text as the deck's notes. Do not edit:",
    "change the notes in `build_deck.js` and build again._",
    "",
    "Slides 1 to 12 are presented (12 minutes), slide 13 is the live demo (3 minutes), slides 14",
    "and 15 are in the PDF and are shown only if asked.",
  ];
  SLIDES.forEach((spec, i) => {
    out.push("", `## Slide ${i + 1}. ${spec.title}`, "", spec.notes.replace(/([^\n])\n(?!\n|- )/g, "$1\\\n"));
  });
  fs.writeFileSync(NOTES_PATH, out.join("\n") + "\n");
  console.log("wrote " + path.relative(ROOT, NOTES_PATH));
}

(async () => {
  checkSources();
  writeNotes();
  await buildPptx();
  await buildPdf(buildHtml());
})().catch((e) => {
  console.error(e.message || e);
  process.exit(1);
});
