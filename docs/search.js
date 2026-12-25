// Finds candidate trials through PubMed's public API, straight from the browser.
const API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/";
const MAX_SEEDS = 60, MAX_LINKED = 300, MAX_TITLE = 50;
const TRIAL = "(randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR randomised[tiab] OR placebo[tiab])";
let queue = Promise.resolve();

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function pubmed(path, params) {
  // PubMed allows three requests a second without a key, so requests start at least 0.36 s apart.
  const turn = queue; let release;
  queue = new Promise(r => (release = r));
  await turn; setTimeout(release, 360);
  const body = new URLSearchParams([...params, ["tool", "trial-finder"]]);
  for (let tries = 0; tries < 4; tries++) {
    try {
      const r = await fetch(API + path, { method: "POST", body });
      if (r.ok) return await r.text();
    } catch (e) { /* network hiccup: try again */ }
    await sleep(1500 * (tries + 1));
  }
  throw new Error("PubMed did not answer. Check your connection and try again in a minute.");
}

async function esearch(term, max, from, to) {
  const p = [["db", "pubmed"], ["retmode", "json"], ["sort", "relevance"], ["retmax", max], ["term", term]];
  if (from) p.push(["datetype", "edat"], ["mindate", from.replaceAll("-", "/")], ["maxdate", to.replaceAll("-", "/")]);
  const r = JSON.parse(await pubmed("esearch.fcgi", p)).esearchresult || {};
  return { count: Number(r.count || 0), ids: r.idlist || [] };
}

async function fetchRecords(ids) {
  const chunks = [];
  for (let i = 0; i < ids.length; i += 200) chunks.push(ids.slice(i, i + 200));
  const parts = await Promise.all(chunks.map(c => pubmed("efetch.fcgi", [["db", "pubmed"], ["retmode", "xml"], ["id", c.join(",")]])));
  return Object.assign({}, ...parts.map(parseArticles));
}

async function findReview(input) {
  const s = input.trim(), link = s.match(/pubmed\.ncbi\.nlm\.nih\.gov\/(\d+)/), doi = s.match(/10\.\d{4,9}\/[^\s?#]+/);
  let id = /^\d{1,9}$/.test(s) ? s : link ? link[1] : null;
  if (!id) {
    const r = await esearch(doi ? `"${doi[0].replace(/\/full$/, "")}"[doi]` : `(${s}) AND (systematic review[pt] OR meta-analysis[pt] OR "Cochrane Database Syst Rev"[journal])`, 1);
    id = r.ids[0];
  }
  const rec = id && (await fetchRecords([id]))[id];
  if (!rec) throw new Error("PubMed has no match for that. Try the review's PubMed ID, its DOI, or its exact title.");
  return rec;
}

const DROP = new Set(("a an the of for in on to and or with without versus vs from by at as after before during among people person persons patients patient adults adult children child treatment treating treatments therapy therapies intervention interventions management managing preventing prevention prevent improving reducing use using effect effects effectiveness other different types type their who are is being having compared based any all non").split(" "));

function titleQuery(title) {
  const t = title.replace(/\.+$/, "").toLowerCase().replace(/[^\w\s\-:()/,]/g, " ").replace(/\([^)]*\)/g, " ");
  return t.split(/\b(?:for|versus|vs|in|on|after|during|to|with|among|following|from|undergoing|by)\b|:/)
    .map(p => (p.match(/[a-z0-9][a-z0-9-]+/g) || []).filter(w => !DROP.has(w))).filter(p => p.length)
    .slice(0, 3).map(p => "(" + p.join(" ") + ")").join(" AND ");
}

function pickSeeds(refs) {
  // An evenly spaced sample keeps repeat searches identical.
  if (refs.length <= MAX_SEEDS) return refs;
  return Array.from({ length: MAX_SEEDS }, (_, i) => refs[Math.floor(i * refs.length / MAX_SEEDS)]);
}

async function similar(seeds, from, to) {
  const term = `(${TRIAL} NOT (systematic review[pt] OR meta-analysis[pt])) AND ("${from.replaceAll("-", "/")}"[edat] : "${to.replaceAll("-", "/")}"[edat])`;
  const xml = await pubmed("elink.fcgi", [["dbfrom", "pubmed"], ["db", "pubmed"], ["linkname", "pubmed_pubmed"], ["cmd", "neighbor"], ["term", term], ...seeds.map(i => ["id", i])]);
  const n = new Map();
  for (const set of new DOMParser().parseFromString(xml, "text/xml").querySelectorAll("LinkSet")) {
    const src = nodeText(set.querySelector("IdList > Id"));
    for (const i of new Set([...set.querySelectorAll("LinkSetDb > Link > Id")].map(nodeText))) if (i !== src) n.set(i, (n.get(i) || 0) + 1);
  }
  return new Map([...n].sort((a, b) => b[1] - a[1]));
}

async function byTitle(title, published, from, to) {
  const q = titleQuery(title);
  if (!q) return [];
  const term = `(${q}) AND ${TRIAL} NOT (systematic review[pt] OR meta-analysis[pt] OR review[pt] OR protocol[ti])`;
  // A query that finds almost nothing before the review came out is too narrow to trust.
  if ((await esearch(term, 0, "1950-01-01", published)).count < 5) return [];
  return (await esearch(term, MAX_TITLE, from, to)).ids;
}

function rank(review, links, seeds, titleIds, records, from, to, model) {
  const cited = new Set(review.refs), hits = new Set(titleIds);
  const ids = [...new Set([...[...links.keys()].slice(0, MAX_LINKED), ...titleIds])].filter(i => {
    const r = records[i];
    return r && r.trial && r.date >= from && r.date <= to && !cited.has(i) && i !== review.pmid;
  });
  if (!ids.length) return [];
  const rows = features(review, ids, records, links, seeds, hits);
  return ids.map((i, k) => ({ ...records[i], links: links.get(i) || 0, inTitle: hits.has(i), score: score(rows[k], model) })).sort((a, b) => b.score - a.score);
}

async function findTrials(review, from, to, model, step) {
  const seeds = [review.pmid, ...pickSeeds(review.refs)];
  step(`Looking for trials similar to ${seeds.length === 1 ? "the review" : `the review and ${seeds.length - 1} papers it cites`}. This can take up to a minute.`);
  const [links, titleIds] = await Promise.all([similar(seeds, from, to), byTitle(review.title, review.date || from, from, to)]);
  const ids = [...new Set([...[...links.keys()].slice(0, MAX_LINKED), ...titleIds])];
  step(`Reading ${ids.length} possible trials.`);
  const records = ids.length ? await fetchRecords(ids) : {};
  return { trials: rank(review, links, seeds.length, titleIds, records, from, to, model), seeds: seeds.length - 1, overflow: links.size > MAX_LINKED };
}
