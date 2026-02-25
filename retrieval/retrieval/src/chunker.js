const { normalizeWhitespace } = require("./pdf_text");

const SECTION_RE = /(?=\b\d+(?:\.\d+){1,3}\.\s+[A-ZÀ-ÿ])/g;
const STEP_RE = /(?=\s(?:\d+\.|[-•]))/g;

const QUERY_HINTS = {
  hgpo: ["hyperglycemie", "oral glucose", "who", "oms", "t0", "t60", "t120", "75g", "50g"],
  "o'sullivan": ["o sullivan", "gestationnel", "50g", "t60"],
  fructose: ["breath test", "test respiratoire", "intolerances", "240 ml"],
  sibo: ["lactulose", "test respiratoire", "2h30", "non realisable chez l'enfant"],
  vomit: ["vomi", "vomissements", "moins de 30 min", "plus de 30 minutes", "code vomi"],
  perim: ["echec", "tube non preleve", "nc", "sqlab", "geslab"],
  hp: ["helicobacter pylori", "uree", "heli-kit", "t30"],
  scab: ["gale", "sarcoptes scabiei", "prelevement"],
  "failed sample collection": ["echec complet", "incident", "reprélèvement", "nc"],
};

function canonicalize(text) {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}

function splitStructuralBlocks(pageText) {
  const bySection = pageText
    .split(SECTION_RE)
    .map((x) => normalizeWhitespace(x))
    .filter(Boolean);

  const blocks = [];
  for (const sectionText of bySection) {
    if (sectionText.length <= 420) {
      blocks.push(sectionText);
      continue;
    }
    const bySteps = sectionText
      .split(STEP_RE)
      .map((x) => normalizeWhitespace(x))
      .filter(Boolean);
    blocks.push(...bySteps);
  }
  return blocks;
}

function slidingWindows(text, maxChars, overlapChars, targetChars) {
  if (text.length <= maxChars) return [text];
  const chunks = [];
  let start = 0;
  while (start < text.length) {
    let end = Math.min(start + targetChars, text.length);
    const softBoundary = text.slice(start, Math.min(start + maxChars, text.length));
    const sentenceCut = Math.max(
      softBoundary.lastIndexOf(". "),
      softBoundary.lastIndexOf("; "),
      softBoundary.lastIndexOf(" : ")
    );
    if (sentenceCut > 140) {
      end = start + sentenceCut + 1;
    } else {
      end = Math.min(start + maxChars, text.length);
    }
    const piece = normalizeWhitespace(text.slice(start, end));
    if (piece) chunks.push(piece);
    if (end >= text.length) break;
    start = Math.max(end - overlapChars, start + 1);
  }
  return chunks;
}

function inferIntentTags(text) {
  const norm = canonicalize(text);
  const hits = [];
  for (const [tag, hints] of Object.entries(QUERY_HINTS)) {
    if (hints.some((h) => norm.includes(canonicalize(h))) || norm.includes(tag)) {
      hits.push(tag);
    }
  }
  return hits;
}

function sectionFromChunk(text, sectionHint) {
  const m = text.match(/^(\d+(?:\.\d+){1,3})\.\s+([^.]{3,120})/);
  if (m) return `${m[1]} ${normalizeWhitespace(m[2])}`;
  return sectionHint || "";
}

function chunkPage(pageObj, opts) {
  const blocks = splitStructuralBlocks(pageObj.text);
  const preliminary = [];

  for (const block of blocks) {
    const pieces = slidingWindows(
      block,
      opts.maxChars,
      opts.overlapChars,
      opts.targetChars
    );
    for (const piece of pieces) {
      if (piece.length < 80) continue;
      preliminary.push({
        text: piece,
        section: sectionFromChunk(piece, pageObj.section_hint),
        intent_tags: inferIntentTags(piece),
      });
    }
  }

  const chunks = [];
  let buffer = null;
  const minChars = Math.floor(opts.targetChars * 0.52);
  for (const part of preliminary) {
    if (!buffer) {
      buffer = { ...part };
      continue;
    }
    const sameSection = buffer.section === part.section;
    const nextLen = buffer.text.length + 1 + part.text.length;
    if (sameSection && nextLen <= opts.maxChars && buffer.text.length < minChars) {
      buffer.text = `${buffer.text} ${part.text}`;
      buffer.intent_tags = [...new Set([...buffer.intent_tags, ...part.intent_tags])];
      continue;
    }
    chunks.push(buffer);
    buffer = { ...part };
  }
  if (buffer) chunks.push(buffer);
  return chunks;
}

function chunkPages(pages, opts) {
  const out = [];
  for (const pageObj of pages) {
    const chunks = chunkPage(pageObj, opts);
    for (const c of chunks) {
      out.push({ ...c, page: pageObj.page });
    }
  }
  return out;
}

function estimateTokens(text) {
  return Math.ceil(text.split(/\s+/).length * 1.3);
}

module.exports = {
  chunkPages,
  estimateTokens,
  inferIntentTags,
  canonicalize,
};
