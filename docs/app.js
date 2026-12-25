const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null)); return n; };
const today = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const link = pmid => `https://pubmed.ncbi.nlm.nih.gov/${pmid}/`;
const nice = d => new Date(d + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
// Shares are how often trials in each band were cited by the real update in the test on past reviews.
const BANDS = [
  { min: 0.3, name: "Strong matches", note: "In testing, about 4 in 10 of these were cited by the real update." },
  { min: 0.05, name: "Possible matches", note: "About 1 in 7 were." },
  { min: 0, name: "Long shots", note: "About 1 in 65 were." },
];
const MONTHS_BEFORE = 12; // Reviews stop searching months before they are published. Same as START in evaluation/evaluate.py.
const monthsBefore = (day, n) => { const [y, m, d] = day.split("-").map(Number), t = y * 12 + m - 1 - n; return `${Math.floor(t / 12)}-${pad(t % 12 + 1)}-${pad(Math.min(d, 28))}`; };
let review = null, found = null, marks = {}, run = 0;

const store = {
  get: k => { try { return JSON.parse(localStorage.getItem(k)) || {}; } catch { return {}; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private window: marks last until the page closes */ } },
};
const say = (t, bad = false) => { $("status").textContent = t; $("status").className = bad ? "error" : ""; };

async function loadReview(q) {
  const me = ++run;
  $("review").hidden = $("results").hidden = true; $("go").disabled = true; say("Finding the review.");
  try {
    const r = await findReview(q);
    if (me !== run) return;
    review = r; found = null; marks = store.get("trial-finder:" + r.pmid); say(""); showReview();
  } catch (e) { if (me === run) say(e.message, true); }
  finally { if (me === run) $("go").disabled = false; }
}

function showReview() {
  const r = review, box = $("review"), now = today();
  const from = el("input", { type: "date", id: "from", value: r.date ? monthsBefore(r.date, MONTHS_BEFORE) : "2015-01-01", max: now });
  const go = el("button", { type: "button", className: "main", textContent: "Find newer trials" });
  go.onclick = () => search(from.value, now, go);
  const note = (...k) => el("p", { className: "note" }, ...k);
  const notes = [];
  if (r.newer) { const b = el("button", { type: "button", className: "link", textContent: "Use the newer version" }); b.onclick = () => { $("q").value = r.newer; loadReview(r.newer); }; notes.push(note("This review has already been updated. ", b, " to see what came after it.")); }
  if (r.retracted) notes.push(note("This review has been retracted."));
  if (!r.isReview && !/Cochrane Database/i.test(r.journal)) notes.push(note("PubMed does not list this as a review. Results may be poor."));
  if (r.refs.length < 5) notes.push(note(`PubMed lists ${r.refs.length ? "only " + plural(r.refs.length, "reference") : "no references"} for this review, so expect to miss more trials than usual.`));
  box.replaceChildren(
    el("h2", {}, el("a", { href: link(r.pmid), target: "_blank", rel: "noopener", textContent: r.title })),
    el("p", { className: "meta", textContent: [r.journal, r.date && "in PubMed since " + nice(r.date), plural(r.refs.length, "linked reference")].filter(Boolean).join(" · ") }),
    ...notes,
    el("div", { className: "from" }, el("div", {}, el("label", { htmlFor: "from", textContent: "Look for trials added since" }), from), go),
    el("p", { className: "hint", textContent: "This starts a year before the review came out, because reviews stop searching months before they are published. If you know its search date, use that. Trials it already cites are left out." }));
  box.hidden = false;
}

async function search(from, to, btn) {
  if (!from || from > to) return say("Choose a start date that is not in the future.", true);
  const me = ++run; btn.disabled = true; $("results").hidden = true;
  try {
    const f = await findTrials(review, from, to, MODEL, t => me === run && say(t));
    if (me !== run) return;
    found = { ...f, from, to }; say(""); showResults();
  } catch (e) { if (me === run) say(e.message, true); }
  finally { btn.disabled = false; }
}

function reason(t) {
  const why = [];
  if (t.links) why.push(`similar to ${plural(t.links, "paper")} behind this review`);
  if (t.inTitle) why.push("matches the review’s title");
  const s = why.join(" and ");
  return s ? s[0].toUpperCase() + s.slice(1) : "";
}

function trialItem(t) {
  const li = el("li", { className: "trial" }), abs = el("p", { className: "abs", hidden: true, textContent: t.abstract || "PubMed has no abstract for this trial." });
  const more = el("button", { type: "button", textContent: "Abstract", ariaExpanded: "false" });
  more.onclick = () => { abs.hidden = !abs.hidden; more.ariaExpanded = String(!abs.hidden); };
  const btns = ["Keep", "Skip"].map(m => {
    const b = el("button", { type: "button", textContent: m });
    b.onclick = () => { marks[t.pmid] = marks[t.pmid] === m ? undefined : m; store.set("trial-finder:" + review.pmid, marks); paint(); count(); };
    return b;
  });
  const paint = () => { btns.forEach(b => (b.ariaPressed = String(marks[t.pmid] === b.textContent))); li.classList.toggle("skip", marks[t.pmid] === "Skip"); };
  li.append(
    el("h3", {}, el("a", { href: link(t.pmid), target: "_blank", rel: "noopener", textContent: t.title || "Untitled record" })),
    el("p", { className: "meta" }, t.retracted ? el("span", { className: "ret", textContent: "Retracted. " }) : null, [t.journal, nice(t.date), reason(t)].filter(Boolean).join(" · ")),
    el("div", { className: "row" }, ...btns, more), abs);
  paint();
  return li;
}

const count = () => { const n = found.trials.filter(t => marks[t.pmid] === "Keep").length; const c = $("kept"); if (c) c.textContent = n ? `${n} kept` : ""; };

function showResults() {
  const box = $("results"), T = found.trials;
  if (!T.length) {
    box.replaceChildren(el("h2", { textContent: "No newer trials found" }), el("p", { className: "meta", textContent: "That does not prove there are none. Try an earlier start date, or run a full search." }));
    box.hidden = false; return;
  }
  const save = el("button", { type: "button", textContent: "Download list (CSV)" }); save.onclick = download;
  const parts = [el("div", { className: "head" }, el("h2", { textContent: `${plural(T.length, "possible trial")} since ${nice(found.from)}` }), el("div", { className: "row" }, el("span", { id: "kept", className: "meta" }), save))];
  if (found.overflow) parts.push(el("p", { className: "meta", textContent: "There were more similar papers than the 300 this tool reads. A later start date will cover the recent ones better." }));
  BANDS.forEach((b, i) => {
    const X = T.filter(t => t.score >= b.min && (i === 0 || t.score < BANDS[i - 1].min));
    if (!X.length) return;
    const ol = el("ol", {}, ...X.map(trialItem)), title = el("h2", { className: "band", textContent: `${b.name} (${X.length})` }), note = el("p", { className: "meta", textContent: b.note });
    parts.push(title, note);
    if (i === 2 && X.length < T.length) {
      ol.hidden = true;
      const show = el("button", { type: "button", textContent: `Show ${plural(X.length, "long shot")}` });
      show.onclick = () => { ol.hidden = false; show.remove(); };
      parts.push(show);
    }
    parts.push(ol);
  });
  box.replaceChildren(...parts); box.hidden = false; count();
}

function download() {
  // A leading ' stops spreadsheets from running a title as a formula.
  const cell = v => { let s = String(v ?? ""); if (/^[=+\-@\t]/.test(s)) s = "'" + s; return `"${s.replaceAll('"', '""')}"`; };
  const rows = [["rank", "pubmed_id", "title", "journal", "added_to_pubmed", "match", "similar_to_papers", "retracted", "your_mark", "link"],
    ...found.trials.map((t, i) => [i + 1, t.pmid, t.title, t.journal, t.date, BANDS.find(b => t.score >= b.min).name, t.links, t.retracted ? "yes" : "", marks[t.pmid] || "", link(t.pmid)])];
  const a = el("a", { href: URL.createObjectURL(new Blob(["\ufeff" + rows.map(r => r.map(cell).join(",")).join("\r\n")], { type: "text/csv" })), download: `newer-trials-${review.pmid}.csv` });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

$("find").onsubmit = e => { e.preventDefault(); if ($("q").value.trim()) loadReview($("q").value); };
document.querySelectorAll("[data-q]").forEach(b => (b.onclick = () => { $("q").value = b.dataset.q; loadReview(b.dataset.q); }));
