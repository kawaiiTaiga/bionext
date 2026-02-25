const { canonicalize } = require("./chunker");

function tokenize(text) {
  return canonicalize(text)
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((x) => x.length > 1);
}

function hashToken(token, dim) {
  let h = 2166136261;
  for (let i = 0; i < token.length; i += 1) {
    h ^= token.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % dim;
}

function embed(text, dim) {
  const vec = new Array(dim).fill(0);
  const tokens = tokenize(text);
  for (const t of tokens) {
    const idx = hashToken(t, dim);
    vec[idx] += 1;
  }
  let norm = 0;
  for (const x of vec) norm += x * x;
  norm = Math.sqrt(norm) || 1;
  for (let i = 0; i < vec.length; i += 1) vec[i] = vec[i] / norm;
  return vec;
}

module.exports = {
  embed,
  tokenize,
};
