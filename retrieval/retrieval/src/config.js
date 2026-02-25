const path = require("path");

const ROOT_DIR = path.resolve(__dirname, "..");

module.exports = {
  ROOT_DIR,
  PDF_DIR: process.env.PDF_DIR || ROOT_DIR,
  PDF_GLOB: /\.pdf$/i,
  MILVUS_ADDRESS: process.env.MILVUS_ADDRESS || "localhost:19530",
  MILVUS_COLLECTION: process.env.MILVUS_COLLECTION || "bionext_prelevements",
  VECTOR_SIZE: Number(process.env.VECTOR_SIZE || 384),
  INDEX_TARGET_CHARS: Number(process.env.INDEX_TARGET_CHARS || 850),
  INDEX_MAX_CHARS: Number(process.env.INDEX_MAX_CHARS || 980),
  INDEX_OVERLAP_CHARS: Number(process.env.INDEX_OVERLAP_CHARS || 140),
  DEFAULT_TOP_K: Number(process.env.TOP_K || 5),
  DEFAULT_CONTEXT_BUDGET_TOKENS: Number(process.env.CONTEXT_BUDGET_TOKENS || 3200),
};
