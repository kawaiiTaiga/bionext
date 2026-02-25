const config = require("./config");
const { estimateTokens, inferIntentTags, canonicalize } = require("./chunker");
const { embed, tokenize } = require("./embedder");
const { makeClient, searchRows } = require("./milvus");

const QUERY_EXPANSIONS = {
  hgpo: ["hyperglycemie provoquee voie orale", "oms", "who", "75g", "t60 t120"],
  "o'sullivan": ["o sullivan", "test 50g", "t60", "diabete gestationnel"],
  fructose: ["test respiratoire fructose", "240 ml eau chaude", "intolerances"],
  sibo: ["test sibo", "lactulose", "2h30", "non realisable enfant"],
  vomit: ["vomissements precoces", "code vomi", "moins de 30 min", "plus de 30 min"],
  perim: ["echec perim vomi", "tube non preleve", "nc sqlab", "biologiste garde"],
  hp: ["helicobacter pylori", "test respiratoire uree", "heli-kit", "t30"],
  scab: ["prelevement gale sarcoptes scabiei", "protocole"],
};

function expandQuery(query, tags) {
  const extra = [];
  for (const tag of tags) {
    if (QUERY_EXPANSIONS[tag]) extra.push(...QUERY_EXPANSIONS[tag]);
  }
  return `${query} ${extra.join(" ")}`.trim();
}

function lexicalScore(query, candidateText) {
  const q = new Set(tokenize(query));
  const c = new Set(tokenize(candidateText));
  if (q.size === 0 || c.size === 0) return 0;
  let overlap = 0;
  for (const t of q) {
    if (c.has(t)) overlap += 1;
  }
  return overlap / Math.max(q.size, 1);
}

function sectionBonus(query, payload) {
  const q = canonicalize(query);
  let bonus = 0;
  if (payload.section && q.includes("protocol") && payload.section.toLowerCase().includes("test")) {
    bonus += 0.03;
  }
  if (q.includes("vomit") && payload.intent_tags?.includes("vomit")) {
    bonus += 0.06;
  }
  if (q.includes("perim") && payload.intent_tags?.includes("perim")) {
    bonus += 0.06;
  }
  return bonus;
}

function cutByBudget(items, budgetTokens) {
  const selected = [];
  let used = 0;
  for (const item of items) {
    const t = estimateTokens(item.payload.text);
    if (used + t > budgetTokens) break;
    selected.push(item);
    used += t;
  }
  return {
    selected,
    used_tokens: used,
  };
}

async function search({
  query,
  topK = config.DEFAULT_TOP_K,
  contextBudgetTokens = config.DEFAULT_CONTEXT_BUDGET_TOKENS,
  client = null,
}) {
  const localClient =
    client ||
    makeClient({
      address: config.MILVUS_ADDRESS,
    });

  const tags = inferIntentTags(query);
  const expanded = expandQuery(query, tags);
  const vector = embed(expanded, config.VECTOR_SIZE);

  const hits = await searchRows(
    localClient,
    config.MILVUS_COLLECTION,
    vector,
    Math.max(topK * 4, 12)
  );

  const reranked = hits
    .map((h) => {
      const lex = lexicalScore(expanded, h.payload.text);
      const sem = Number(h.score || 0);
      const bonus = sectionBonus(expanded, h.payload);
      return {
        ...h,
        score_final: sem * 0.72 + lex * 0.28 + bonus,
      };
    })
    .sort((a, b) => b.score_final - a.score_final)
    .slice(0, Math.max(topK, 1));

  const budgeted = cutByBudget(reranked, contextBudgetTokens);
  return {
    query,
    expanded_query: expanded,
    intent_tags: tags,
    top_k: topK,
    context_budget_tokens: contextBudgetTokens,
    used_tokens: budgeted.used_tokens,
    results: budgeted.selected.map((x) => ({
      id: x.id,
      score: x.score_final,
      source_file: x.payload.source_file,
      page: x.payload.page,
      section: x.payload.section,
      token_estimate: x.payload.token_estimate,
      text: x.payload.text,
      intent_tags: x.payload.intent_tags,
    })),
  };
}

module.exports = {
  search,
};
