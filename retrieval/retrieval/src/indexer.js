const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const config = require("./config");
const { listPdfFiles, extractPdfPages } = require("./pdf_text");
const { chunkPages, estimateTokens } = require("./chunker");
const { embed } = require("./embedder");
const { FIELDS, makeClient, ensureCollection, upsertRows } = require("./milvus");

function nowIso() {
  return new Date().toISOString();
}

function buildChunkRow(chunk, filePath) {
  return {
    [FIELDS.id]: crypto.randomUUID(),
    [FIELDS.vector]: embed(chunk.text, config.VECTOR_SIZE),
    [FIELDS.text]: chunk.text,
    [FIELDS.source_file]: path.basename(filePath),
    [FIELDS.page]: chunk.page,
    [FIELDS.section]: chunk.section || "",
    [FIELDS.ingested_at]: nowIso(),
    [FIELDS.intent_tags]: chunk.intent_tags.join(","),
    [FIELDS.token_estimate]: estimateTokens(chunk.text),
  };
}

function summarizeLengths(chunks) {
  const lens = chunks.map((c) => c.text.length);
  const total = lens.reduce((a, b) => a + b, 0);
  return {
    total_chunks: lens.length,
    avg_chunk_chars: lens.length ? Math.round(total / lens.length) : 0,
    max_chunk_chars: lens.length ? Math.max(...lens) : 0,
  };
}

async function indexFile(client, filePath, startedAt) {
  const pages = await extractPdfPages(filePath);
  const chunks = chunkPages(pages, {
    targetChars: config.INDEX_TARGET_CHARS,
    maxChars: config.INDEX_MAX_CHARS,
    overlapChars: config.INDEX_OVERLAP_CHARS,
  });

  if (process.env.DRY_RUN !== "1") {
    const rows = chunks.map((chunk) => buildChunkRow(chunk, filePath));

    const batchSize = 128;
    for (let i = 0; i < rows.length; i += batchSize) {
      const batch = rows.slice(i, i + batchSize);
      await upsertRows(client, config.MILVUS_COLLECTION, batch);
    }
  }

  const summary = summarizeLengths(chunks);
  summary.source_file = path.basename(filePath);
  summary.pages = pages.length;
  summary.indexing_seconds = Number((Date.now() - startedAt) / 1000).toFixed(2);
  return summary;
}

async function run() {
  const t0 = Date.now();
  const dryRun = process.env.DRY_RUN === "1";
  const client = dryRun
    ? null
    : makeClient({
        address: config.MILVUS_ADDRESS,
      });

  if (!dryRun) {
    await ensureCollection(client, config.MILVUS_COLLECTION, config.VECTOR_SIZE);
  }
  const files = listPdfFiles(config.PDF_DIR, config.PDF_GLOB);
  if (files.length === 0) {
    throw new Error(`No PDF found in ${config.PDF_DIR}`);
  }

  const reportRows = [];
  for (const filePath of files) {
    const row = await indexFile(client, filePath, t0);
    reportRows.push(row);
  }

  const totalChunks = reportRows.reduce((acc, r) => acc + r.total_chunks, 0);
  const totalSeconds = Number((Date.now() - t0) / 1000).toFixed(2);
  const report = {
    indexed_at: nowIso(),
    dry_run: dryRun,
    milvus_address: config.MILVUS_ADDRESS,
    collection: config.MILVUS_COLLECTION,
    files: reportRows,
    total_chunks: totalChunks,
    total_indexing_seconds: totalSeconds,
  };

  const outPath = path.join(config.ROOT_DIR, "indexing_report.json");
  fs.writeFileSync(outPath, `${JSON.stringify(report, null, 2)}\n`, "utf-8");
  if (dryRun) {
    console.log(`DRY_RUN complete. Built ${totalChunks} chunks (no Milvus write).`);
  } else {
    console.log(`Indexed ${totalChunks} chunks into '${config.MILVUS_COLLECTION}'.`);
  }
  console.log(`Report written: ${outPath}`);
}

if (require.main === module) {
  run().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}

module.exports = { run };
