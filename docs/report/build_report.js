#!/usr/bin/env node
/*
 * Builds the final report from its one source, docs/report/final-report.md:
 *
 *   docs/report/FormCoach_Final_Report.docx   for Word (editing and submission)
 *   docs/report/FormCoach_Final_Report.pdf    printed by Chromium from an HTML copy
 *
 * Both files are made from the same parsed Markdown, so they carry the same text, tables and
 * figures. The PDF is NOT an export of the .docx: page breaks can differ between the two. If
 * someone edits the .docx by hand, export the PDF from Word instead, and do not run this again
 * (it overwrites the .docx).
 *
 * Run from the repository root:
 *
 *   npm install --prefix /some/scratch/dir docx           # once, outside the repository
 *   uv run python docs/report/figures/make_result_figures.py   # if a report under reports/ changed
 *   NODE_PATH=/some/scratch/dir/node_modules \
 *   PLAYWRIGHT=/path/to/node_modules/playwright \
 *     node docs/report/build_report.js
 *
 * Without PLAYWRIGHT only the .docx and the HTML are written. REPORT_TMP=/dir chooses where the
 * HTML goes (default: a folder in the system temp dir).
 *
 * The Markdown it understands is what the report uses: # ## ### headings, paragraphs, pipe
 * tables, "- " lists, **bold**, *italic*, `code`, and a paragraph of one or more images written
 * ![alt](path){width=inches}. HTML comments (the team notes) are left out.
 */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const docx = require("docx");

const ROOT = path.resolve(__dirname, "..", "..");
const SRC = path.join(__dirname, "final-report.md");
const DOCX_PATH = path.join(__dirname, "FormCoach_Final_Report.docx");
const PDF_PATH = path.join(__dirname, "FormCoach_Final_Report.pdf");
const TMP = process.env.REPORT_TMP || fs.mkdtempSync(path.join(os.tmpdir(), "formcoach-report-"));

const PAGE_W_IN = 8.5, PAGE_H_IN = 11, MARGIN_IN = 1;
const TEXT_W_IN = PAGE_W_IN - 2 * MARGIN_IN;
const FONT = "Arial";
const BODY_PT = 11, TABLE_PT = 9, CAPTION_PT = 10;
const SMALL_TABLE_ROWS = 8; // a table with at most this many rows is kept on one page

// ---------------------------------------------------------------------------------------
// Markdown -> blocks
// ---------------------------------------------------------------------------------------

/** A number stays on one line with its unit ("2 s", "13.4 ms"): no-break space between them. */
const unit = (t) => t.replace(/(\d) (s|ms|Hz|KB|GB|MB|h)\b/g, "$1\u00a0$2");

/** Inline text -> runs [{t, b, i, code}]. */
function inline(text) {
  const runs = inlineRaw(text);
  runs.forEach((r) => { if (!r.code) r.t = unit(r.t); });
  return runs;
}

function inlineRaw(text) {
  const runs = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) runs.push({ t: text.slice(last, m.index) });
    const tok = m[0];
    if (tok.startsWith("**")) runs.push({ t: tok.slice(2, -2), b: true });
    else if (tok.startsWith("`")) runs.push({ t: tok.slice(1, -1), code: true });
    else runs.push({ t: tok.slice(1, -1), i: true });
    last = m.index + tok.length;
  }
  if (last < text.length) runs.push({ t: text.slice(last) });
  return runs;
}

const IMG_RE = /!\[([^\]]*)\]\(([^)]+)\)(?:\{width=([0-9.]+)\})?/g;

function parse(md) {
  const lines = md.replace(/<!--[\s\S]*?-->/g, "").split("\n");
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const h = /^(#{1,3}) (.*)$/.exec(line);
    if (h) { blocks.push({ k: "h", level: h[1].length, text: h[2].trim() }); i++; continue; }
    if (line.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        rows.push(lines[i].trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        i++;
      }
      const head = rows[0];
      const body = rows.slice(2); // rows[1] is the |---| line
      blocks.push({ k: "table", head, body, plain: head.every((c) => !c) });
      continue;
    }
    if (line.startsWith("- ")) {
      const items = [];
      while (i < lines.length && (lines[i].startsWith("- ") || /^ {2}\S/.test(lines[i]))) {
        if (lines[i].startsWith("- ")) items.push(lines[i].slice(2).trim());
        else items[items.length - 1] += " " + lines[i].trim();
        i++;
      }
      blocks.push({ k: "list", items });
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,3} |\||- )/.test(lines[i])) { para.push(lines[i].trim()); i++; }
    const text = para.join(" ");
    const imgs = [...text.matchAll(IMG_RE)];
    if (imgs.length && !text.replace(IMG_RE, "").trim()) {
      blocks.push({ k: "images", imgs: imgs.map((m) => ({ alt: m[1], file: path.resolve(__dirname, m[2]), w: parseFloat(m[3] || "5") })) });
    } else {
      blocks.push({ k: "p", text, caption: /^\*\*(Table|Figure) \d+\.\*\*/.test(text), figcap: /^\*\*Figure \d+\.\*\*/.test(text), sub: /^\*[^*]+\*$/.test(text) });
    }
  }
  return blocks;
}

/** Pixel size of a PNG or JPEG file. */
function imageSize(file) {
  const b = fs.readFileSync(file);
  if (b[0] === 0x89 && b.toString("ascii", 1, 4) === "PNG") return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), type: "png", data: b };
  let o = 2;
  while (o < b.length) {
    const marker = b[o + 1], len = b.readUInt16BE(o + 2);
    if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
      return { w: b.readUInt16BE(o + 7), h: b.readUInt16BE(o + 5), type: "jpg", data: b };
    }
    o += 2 + len;
  }
  throw new Error("cannot read the size of " + file);
}

/** Column widths in inches, from the length of the longest cell (bounded), summing to TEXT_W_IN. */
function columnWidths(block) {
  const rows = [block.head, ...block.body];
  const n = block.head.length;
  if (block.plain) return [1.2, TEXT_W_IN - 1.2];
  const plain = (c) => c.replace(/[*`]/g, "");
  const longestWord = (c) => Math.max(...plain(c).split(/\s+/).map((w) => w.length), 1);
  const weight = [], floor = [];
  for (let c = 0; c < n; c++) {
    const cells = rows.map((r) => r[c] || "");
    weight.push(Math.min(Math.max(...cells.map((x) => plain(x).length)), 46) + 3);
    floor.push(Math.max(...cells.map(longestWord)) * 0.072 + 0.16); // room for the longest word at 9 pt
  }
  const total = weight.reduce((a, b) => a + b, 0);
  let w = weight.map((x, c) => Math.max((x / total) * TEXT_W_IN, floor[c]));
  const over = w.reduce((a, b) => a + b, 0) - TEXT_W_IN;
  if (over > 0) { // take the excess from the columns that have slack
    const slack = w.map((x, c) => x - floor[c]);
    const slackSum = slack.reduce((a, b) => a + b, 0) || 1;
    w = w.map((x, c) => x - (over * slack[c]) / slackSum);
  }
  return w;
}

// ---------------------------------------------------------------------------------------
// Renderer 1: Word
// ---------------------------------------------------------------------------------------

const DXA = (inches) => Math.round(inches * 1440);

function textRuns(text, base = {}) {
  return inline(text).map((r) => new docx.TextRun({
    text: r.t, bold: r.b || base.bold, italics: r.i || base.italics,
    font: r.code ? "Courier New" : FONT, size: (r.code ? (base.pt || BODY_PT) - 1 : base.pt || BODY_PT) * 2,
  }));
}

function buildDocx(blocks) {
  const D = docx;
  const border = { style: D.BorderStyle.SINGLE, size: 4, color: "BFC5CC" };
  const children = [];
  blocks.forEach((b, idx) => {
    if (b.k === "h") {
      if (b.level === 1) {
        children.push(new D.Paragraph({ heading: D.HeadingLevel.TITLE, alignment: D.AlignmentType.CENTER, children: [new D.TextRun({ text: b.text, font: FONT, bold: true, size: 36 })] }));
      } else {
        children.push(new D.Paragraph({
          heading: b.level === 2 ? D.HeadingLevel.HEADING_1 : D.HeadingLevel.HEADING_2,
          children: [new D.TextRun({ text: b.text, font: FONT, bold: true, size: b.level === 2 ? 28 : 24 })],
        }));
      }
    } else if (b.k === "p") {
      const next = blocks[idx + 1];
      children.push(new D.Paragraph({
        alignment: b.sub ? D.AlignmentType.CENTER : D.AlignmentType.LEFT,
        keepNext: b.caption && next && next.k === "table",
        spacing: { before: 0, after: b.figcap ? 200 : b.caption ? 80 : 140, line: 276 },
        children: textRuns(b.text, { pt: b.caption ? CAPTION_PT : BODY_PT }),
      }));
    } else if (b.k === "list") {
      b.items.forEach((item) => children.push(new D.Paragraph({
        numbering: { reference: "bullets", level: 0 }, spacing: { before: 0, after: 80, line: 276 }, children: textRuns(item),
      })));
    } else if (b.k === "images") {
      const runs = [];
      b.imgs.forEach((im, k) => {
        const s = imageSize(im.file);
        if (k) runs.push(new D.TextRun({ text: "  " }));
        runs.push(new D.ImageRun({
          type: s.type, data: s.data,
          transformation: { width: Math.round(im.w * 96), height: Math.round(im.w * 96 * (s.h / s.w)) },
          altText: { title: im.alt, description: im.alt, name: path.basename(im.file) },
        }));
      });
      children.push(new D.Paragraph({ alignment: D.AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 80 }, children: runs }));
    } else if (b.k === "table") {
      const widths = columnWidths(b).map(DXA);
      widths[widths.length - 1] += DXA(TEXT_W_IN) - widths.reduce((a, c) => a + c, 0);
      const small = b.body.length <= SMALL_TABLE_ROWS;
      const cell = (text, c, head, keep) => new D.TableCell({
        width: { size: widths[c], type: D.WidthType.DXA },
        margins: { top: 50, bottom: 50, left: 80, right: 80 },
        shading: head ? { type: D.ShadingType.CLEAR, color: "auto", fill: "EEF1F4" } : undefined,
        borders: { top: border, bottom: border, left: border, right: border },
        children: [new D.Paragraph({ keepNext: keep, spacing: { before: 0, after: 0 }, children: textRuns(text, { pt: TABLE_PT, bold: head }) })],
      });
      const rows = [];
      if (!b.plain) rows.push(new D.TableRow({ tableHeader: true, cantSplit: true, children: b.head.map((t, c) => cell(t, c, true, true)) }));
      // Word keeps rows together when their paragraphs are "keep with next"; the last row is left free.
      b.body.forEach((r, k) => rows.push(new D.TableRow({ cantSplit: true, children: b.head.map((_, c) => cell(r[c] || "", c, false, small && k < b.body.length - 1)) })));
      children.push(new D.Table({ width: { size: DXA(TEXT_W_IN), type: D.WidthType.DXA }, columnWidths: widths, rows }));
      children.push(new D.Paragraph({ spacing: { before: 0, after: 140 }, children: [] }));
    }
  });

  const heading = (size, before, after) => ({ run: { font: FONT, size, bold: true, color: "000000" }, paragraph: { spacing: { before, after }, keepNext: true } });
  const doc = new D.Document({
    creator: "FormCoach", title: "FormCoach: Final Report",
    styles: {
      default: {
        document: { run: { font: FONT, size: BODY_PT * 2 } },
        title: heading(36, 0, 120), heading1: heading(28, 280, 120), heading2: heading(24, 200, 100),
      },
    },
    numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: D.LevelFormat.BULLET, text: "•", alignment: D.AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] }] },
    sections: [{
      properties: { page: { size: { width: DXA(PAGE_W_IN), height: DXA(PAGE_H_IN) }, margin: { top: DXA(MARGIN_IN), bottom: DXA(MARGIN_IN), left: DXA(MARGIN_IN), right: DXA(MARGIN_IN) } } },
      footers: { default: new D.Footer({ children: [new D.Paragraph({ alignment: D.AlignmentType.CENTER, children: [new D.TextRun({ children: [D.PageNumber.CURRENT], font: FONT, size: 18 })] })] }) },
      children,
    }],
  });
  return D.Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(DOCX_PATH, buf); console.log("wrote " + path.relative(ROOT, DOCX_PATH)); });
}

// ---------------------------------------------------------------------------------------
// Renderer 2: HTML, printed to PDF
// ---------------------------------------------------------------------------------------

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const html = (text) => inline(text).map((r) => {
  let t = esc(r.t);
  if (r.code) t = `<code>${t}</code>`;
  if (r.b) t = `<b>${t}</b>`;
  if (r.i) t = `<i>${t}</i>`;
  return t;
}).join("");

function buildHtml(blocks) {
  const out = blocks.map((b) => {
    if (b.k === "h") return `<h${b.level}>${esc(b.text)}</h${b.level}>`;
    if (b.k === "p") return `<p class="${b.figcap ? "cap figcap" : b.caption ? "cap" : b.sub ? "sub" : ""}">${html(b.text)}</p>`;
    if (b.k === "list") return `<ul>${b.items.map((x) => `<li>${html(x)}</li>`).join("")}</ul>`;
    if (b.k === "images") {
      return `<p class="fig">${b.imgs.map((im) => `<img alt="${esc(im.alt)}" style="width:${im.w}in" src="file://${im.file}">`).join(" ")}</p>`;
    }
    const w = columnWidths(b);
    const cols = w.map((x) => `<col style="width:${x}in">`).join("");
    const head = b.plain ? "" : `<thead><tr>${b.head.map((c) => `<th>${html(c)}</th>`).join("")}</tr></thead>`;
    const body = b.body.map((r) => `<tr>${b.head.map((_, c) => `<td>${html(r[c] || "")}</td>`).join("")}</tr>`).join("");
    return `<table${b.body.length <= SMALL_TABLE_ROWS ? ' class="small"' : ""}><colgroup>${cols}</colgroup>${head}<tbody>${body}</tbody></table>`;
  });
  const page = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>FormCoach: Final Report</title><style>
@page { size: Letter; margin: ${MARGIN_IN}in; }
body { font-family: Arial, Arimo, "Liberation Sans", sans-serif; font-size: ${BODY_PT}pt; line-height: 1.32; color: #000; margin: 0; }
h1 { font-size: 18pt; text-align: center; margin: 0 0 6pt; }
h2 { font-size: 14pt; margin: 14pt 0 6pt; break-after: avoid; }
h3 { font-size: 12pt; margin: 10pt 0 5pt; break-after: avoid; }
p { margin: 0 0 7pt; }
p.sub { text-align: center; }
p.cap { font-size: ${CAPTION_PT}pt; margin-bottom: 4pt; break-after: avoid; }
p.figcap { margin-bottom: 10pt; break-after: auto; }
p.fig { text-align: center; margin: 6pt 0 4pt; break-after: avoid; }
p.fig img { vertical-align: middle; }
ul { margin: 0 0 7pt; padding-left: 18pt; } li { margin-bottom: 4pt; }
table { border-collapse: collapse; table-layout: fixed; width: ${TEXT_W_IN}in; margin: 0 0 9pt; font-size: ${TABLE_PT}pt; line-height: 1.25; }
th, td { border: 0.5pt solid #bfc5cc; padding: 2.5pt 4pt; text-align: left; vertical-align: top; overflow-wrap: break-word; }
th { background: #eef1f4; } tr { break-inside: avoid; } table.small { break-inside: avoid; }
code { font-family: "Courier New", "Liberation Mono", monospace; font-size: 0.92em; }
</style></head><body>${out.join("\n")}</body></html>`;
  const file = path.join(TMP, "FormCoach_Final_Report.html");
  fs.writeFileSync(file, page);
  console.log("wrote " + file);
  return file;
}

async function buildPdf(htmlFile) {
  if (!process.env.PLAYWRIGHT) { console.log("PLAYWRIGHT not set: no PDF written"); return; }
  const { chromium } = require(process.env.PLAYWRIGHT);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto("file://" + htmlFile);
  const cut = await page.evaluate(() => [...document.querySelectorAll("td, th")].filter((c) => c.scrollWidth > c.clientWidth + 1).map((c) => c.textContent.slice(0, 40)));
  if (cut.length) console.warn("TABLE CELLS TOO NARROW:\n  " + cut.join("\n  "));
  await page.pdf({
    path: PDF_PATH, format: "Letter", printBackground: true, displayHeaderFooter: true,
    headerTemplate: "<span></span>",
    footerTemplate: '<div style="width:100%;text-align:center;font-family:Arial;font-size:9pt"><span class="pageNumber"></span></div>',
    margin: { top: MARGIN_IN + "in", bottom: MARGIN_IN + "in", left: MARGIN_IN + "in", right: MARGIN_IN + "in" },
  });
  await browser.close();
  console.log("wrote " + path.relative(ROOT, PDF_PATH));
}

(async () => {
  const blocks = parse(fs.readFileSync(SRC, "utf8"));
  await buildDocx(blocks);
  await buildPdf(buildHtml(blocks));
})().catch((e) => { console.error(e.message || e); process.exit(1); });
