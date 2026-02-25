const { MilvusClient, DataType } = require("@zilliz/milvus2-sdk-node");

const FIELDS = {
  id: "id",
  vector: "vector",
  text: "text",
  source_file: "source_file",
  page: "page",
  section: "section",
  ingested_at: "ingested_at",
  intent_tags: "intent_tags",
  token_estimate: "token_estimate",
};

function makeClient({ address }) {
  return new MilvusClient(address);
}

async function ensureCollection(client, collectionName, vectorSize) {
  const has = await client.hasCollection({ collection_name: collectionName });
  if (!has.value) {
    await client.createCollection({
      collection_name: collectionName,
      fields: [
        {
          name: FIELDS.id,
          data_type: DataType.VarChar,
          is_primary_key: true,
          autoID: false,
          max_length: 64,
        },
        {
          name: FIELDS.vector,
          data_type: DataType.FloatVector,
          dim: vectorSize,
        },
        {
          name: FIELDS.text,
          data_type: DataType.VarChar,
          max_length: 65535,
        },
        {
          name: FIELDS.source_file,
          data_type: DataType.VarChar,
          max_length: 256,
        },
        {
          name: FIELDS.page,
          data_type: DataType.Int64,
        },
        {
          name: FIELDS.section,
          data_type: DataType.VarChar,
          max_length: 512,
        },
        {
          name: FIELDS.ingested_at,
          data_type: DataType.VarChar,
          max_length: 64,
        },
        {
          name: FIELDS.intent_tags,
          data_type: DataType.VarChar,
          max_length: 512,
        },
        {
          name: FIELDS.token_estimate,
          data_type: DataType.Int64,
        },
      ],
    });

    await client.createIndex({
      collection_name: collectionName,
      field_name: FIELDS.vector,
      index_name: "idx_vector",
      index_type: "AUTOINDEX",
      metric_type: "COSINE",
      params: {},
    });
  }
  await client.loadCollection({ collection_name: collectionName });
}

async function upsertRows(client, collectionName, rows) {
  if (!rows.length) return;
  await client.upsert({
    collection_name: collectionName,
    data: rows,
  });
  await client.flush({ collection_names: [collectionName] });
}

async function searchRows(client, collectionName, vector, limit) {
  await client.loadCollection({ collection_name: collectionName });
  const res = await client.search({
    collection_name: collectionName,
    anns_field: FIELDS.vector,
    data: [vector],
    limit,
    metric_type: "COSINE",
    output_fields: [
      FIELDS.text,
      FIELDS.source_file,
      FIELDS.page,
      FIELDS.section,
      FIELDS.ingested_at,
      FIELDS.intent_tags,
      FIELDS.token_estimate,
    ],
    params: {
      nprobe: 16,
    },
  });

  const items = Array.isArray(res.results?.[0]) ? res.results[0] : res.results || [];
  return items.map((it) => ({
    id: it.id,
    score: it.score,
    payload: {
      text: it[FIELDS.text] || "",
      source_file: it[FIELDS.source_file] || "",
      page: Number(it[FIELDS.page] || 0),
      section: it[FIELDS.section] || "",
      ingested_at: it[FIELDS.ingested_at] || "",
      intent_tags: (it[FIELDS.intent_tags] || "")
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      token_estimate: Number(it[FIELDS.token_estimate] || 0),
    },
  }));
}

module.exports = {
  FIELDS,
  makeClient,
  ensureCollection,
  upsertRows,
  searchRows,
};
