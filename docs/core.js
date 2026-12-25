// Ranking. Mirrors evaluation/core.py; tests/ checks that both give the same scores.
const STOP = new Set(("the and for with was were are from that this than not but had has have been between among after before during " +
  "into who which their its our can may all any both each more most other such study studies trial trials patients " +
  "participants results methods background conclusion conclusions objective objectives group groups").split(" "));

const nodeText = n => (n ? n.textContent : "");
const pad = n => String(n).padStart(2, "0");

function parseArticles(xml) {
  const doc = new DOMParser().parseFromString(xml, "text/xml"), out = {};
  for (const a of doc.querySelectorAll("PubmedArticle")) {
    const title = nodeText(a.querySelector("ArticleTitle"));
    const abstract = [...a.querySelectorAll("Article > Abstract > AbstractText")].map(nodeText).join(" ");
    const types = new Set([...a.querySelectorAll("PublicationType")].map(nodeText));
    const e = a.querySelector('PubmedData > History > PubMedPubDate[PubStatus="entrez"]');
    const part = k => Number(nodeText(e.querySelector(k)));
    const date = e ? `${part("Year")}-${pad(part("Month"))}-${pad(part("Day"))}` : "";
    const indexed = types.has("Randomized Controlled Trial") || types.has("Controlled Clinical Trial");
    const worded = /\brandomi[sz]ed\b|\bplacebo\b/i.test(title + " " + abstract);
    const secondary = ["Review", "Systematic Review", "Meta-Analysis", "Practice Guideline"].some(t => types.has(t)) ||
      /\bprotocol\b|systematic review|meta-analy/i.test(title);
    const pmid = nodeText(a.querySelector("MedlineCitation > PMID"));
    out[pmid] = {
      pmid, title, abstract, date, indexed, trial: (indexed || worded) && !secondary, isReview: secondary,
      retracted: types.has("Retracted Publication"),
      journal: nodeText(a.querySelector("Journal > ISOAbbreviation")) || nodeText(a.querySelector("Journal > Title")),
      refs: [...new Set([...a.querySelectorAll('PubmedData > ReferenceList ArticleId[IdType="pubmed"]')].map(nodeText).filter(x => /^\d+$/.test(x)))],
      newer: nodeText(a.querySelector('CommentsCorrections[RefType="UpdateIn"] > PMID')),
    };
  }
  return out;
}

const tokens = s => (s.toLowerCase().match(/[a-z][a-z0-9-]{2,}/g) || []).filter(t => !STOP.has(t));

function vector(s, idf) {
  const n = new Map(), v = new Map();
  for (const t of tokens(s)) n.set(t, (n.get(t) || 0) + 1);
  let sq = 0;
  for (const [t, c] of n) { const x = (1 + Math.log(c)) * (idf.get(t) || 0); v.set(t, x); sq += x * x; }
  const norm = Math.sqrt(sq) || 1;
  for (const [t, x] of v) v.set(t, x / norm);
  return v;
}

function cosine(a, b) {
  if (b.size < a.size) [a, b] = [b, a];
  let s = 0;
  for (const [t, x] of a) s += x * (b.get(t) || 0);
  return s;
}

function features(review, ids, records, links, seeds, titleHits) {
  const docs = ids.map(i => records[i].title + " " + records[i].abstract), df = new Map(), idf = new Map();
  for (const d of docs) for (const t of new Set(tokens(d))) df.set(t, (df.get(t) || 0) + 1);
  for (const [t, n] of df) idf.set(t, Math.log((docs.length + 1) / (n + 1)) + 1);
  const vt = vector(review.title, idf), va = vector(review.title + " " + review.abstract, idf);
  return ids.map((i, k) => {
    const v = vector(docs[k], idf), n = links.get(i) || 0;
    return [Math.log1p(n), n / seeds, titleHits.has(i) ? 1 : 0, cosine(v, vt), cosine(v, va), records[i].indexed ? 1 : 0, Math.log1p(ids.length)];
  });
}

function score(row, m) {
  return 1 / (1 + Math.exp(-(m.intercept + row.reduce((s, x, i) => s + m.coef[i] * (x - m.mean[i]) / m.scale[i], 0))));
}
