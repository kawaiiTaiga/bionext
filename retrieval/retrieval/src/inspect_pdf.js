const path = require("path");
const config = require("./config");
const { listPdfFiles, extractPdfPages } = require("./pdf_text");

async function run() {
  const files = listPdfFiles(config.PDF_DIR, config.PDF_GLOB);
  for (const file of files) {
    const pages = await extractPdfPages(file);
    console.log(`\n=== ${path.basename(file)} (${pages.length} pages) ===`);
    for (const p of pages) {
      if (!p.text) continue;
      const snippet = p.text.slice(0, 220).replace(/\s+/g, " ");
      console.log(`[p${p.page}] ${snippet}`);
    }
  }
}

if (require.main === module) {
  run().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
