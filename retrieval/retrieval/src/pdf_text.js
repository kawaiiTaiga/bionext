const fs = require("fs");
const path = require("path");

let pdfjsPromise;
function getPdfJs() {
  if (!pdfjsPromise) {
    pdfjsPromise = import("pdfjs-dist/legacy/build/pdf.mjs");
  }
  return pdfjsPromise;
}

function normalizeWhitespace(text) {
  return text.replace(/\s+/g, " ").trim();
}

function stripHeaderFooter(text) {
  const compact = normalizeWhitespace(text);
  return normalizeWhitespace(
    compact
      .replace(/^.*?Page\s+\d+\s+sur\s+\d+\s+/i, "")
      .replace(/Mode opératoir[e]?\s+PRELEVEM[\w\s.-]{0,180}MO_PREA_[\d_]+/gi, "")
      .replace(/Date d’application\s*:\s*\d{2}\/\d{2}\/\d{4}/gi, "")
      .replace(/\bRédacteur\b[\s\S]{0,120}\bApprobateur\b[\s\S]{0,120}/gi, "")
  );
}

function guessSection(pageText) {
  const m = pageText.match(/\b(\d+(?:\.\d+)+)\.\s+([^.]{3,120})/);
  if (!m) return "";
  return `${m[1]} ${normalizeWhitespace(m[2])}`;
}

async function extractPdfPages(filePath) {
  const pdfjs = await getPdfJs();
  const pdfjsRoot = path.dirname(require.resolve("pdfjs-dist/package.json"));
  const data = new Uint8Array(fs.readFileSync(filePath));
  const doc = await pdfjs.getDocument({
    data,
    useWorkerFetch: false,
    isEvalSupported: false,
    standardFontDataUrl: `${pdfjsRoot}/standard_fonts/`,
  }).promise;

  const pages = [];
  for (let pageNum = 1; pageNum <= doc.numPages; pageNum += 1) {
    const page = await doc.getPage(pageNum);
    const content = await page.getTextContent();
    const raw = content.items.map((x) => x.str).join(" ");
    const clean = stripHeaderFooter(raw);
    pages.push({
      page: pageNum,
      text: clean,
      section_hint: guessSection(clean),
    });
  }
  return pages;
}

function listPdfFiles(pdfDir, fileRegex) {
  return fs
    .readdirSync(pdfDir)
    .filter((name) => fileRegex.test(name))
    .map((name) => path.join(pdfDir, name))
    .sort();
}

module.exports = {
  extractPdfPages,
  listPdfFiles,
  normalizeWhitespace,
};
