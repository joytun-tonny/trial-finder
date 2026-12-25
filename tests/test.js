// node tests/test.js          offline checks (needs Playwright)
// node tests/test.js --live   also runs one real search against PubMed
const { chromium } = require("playwright"), fs = require("fs"), path = require("path"), assert = require("assert");
(async () => {
  const b = await chromium.launch(), page = await b.newPage({ viewport: { width: 1000, height: 900 } }), errs = [];
  page.on("pageerror", e => errs.push(e.message)); let hiccups = 0; page.on("requestfailed", () => hiccups++); page.on("response", r => r.ok() || hiccups++);
  await page.goto("file://" + path.resolve(__dirname, "../dist/trial-finder.html"));
  for (const file of [path.join(__dirname, "fixture.json"), ...(process.env.EXTRA || "").split(",").filter(Boolean)]) {
    const F = JSON.parse(fs.readFileSync(file)), r = await page.evaluate(F => {
      const rec = parseArticles(F.xml);
      return { rec, scores: features(F.review, F.ids, rec, new Map(Object.entries(F.links)), F.seeds, new Set(F.hits)).map(x => score(x, MODEL)) };
    }, F);
    for (const [i, x] of Object.entries(F.records)) for (const k in x) assert.strictEqual(r.rec[i][k], x[k], `${i} ${k}`);
    const d = Math.max(...r.scores.map((s, i) => Math.abs(s - F.scores[i])));
    assert(d < 1e-9, "scores differ by " + d); console.log("ok same scores as Python:", F.ids.length, "trials, largest gap", d);
  }
  const F = JSON.parse(fs.readFileSync(path.join(__dirname, "fixture.json")));
  assert.deepStrictEqual(await page.evaluate(F => F.titles.map(([t]) => titleQuery(t)), F), F.titles.map(x => x[1]));
  assert.deepStrictEqual(await page.evaluate(F => F.seed_picks.map(([n]) => pickSeeds([...Array(n).keys()])), F), F.seed_picks.map(x => x[1]));
  assert.strictEqual(await page.evaluate(() => monthsBefore("2020-01-31", 12)), "2019-01-28");
  console.log("ok same title queries and cited-paper picks as Python");
  if (process.argv.includes("--live")) {
    const S = process.env.SHOTS, t0 = Date.now();
    await page.click('[data-q="33052602"]'); await page.waitForSelector("#review:not([hidden])", { timeout: 60000 });
    if (S) await page.screenshot({ path: S + "/1.png" });
    await page.click("#review button.main"); await page.waitForSelector("#results:not([hidden])", { timeout: 240000 });
    const T = await page.evaluate(() => found.trials.map(t => [t.pmid, +t.score.toFixed(2), t.date, t.title.slice(0, 90), t.links]));
    console.log("live search:", T.length, "trials in", Math.round((Date.now() - t0) / 1000), "s"); T.slice(0, 8).forEach(x => console.log("  ", x.join(" | ")));
    assert(T.length > 20);
    await page.click("li.trial button >> nth=0"); assert.strictEqual(await page.textContent("#kept"), "1 kept");
    const [dl] = await Promise.all([page.waitForEvent("download"), page.click("text=Download list (CSV)")]);
    const csv = fs.readFileSync(await dl.path(), "utf8"); assert.strictEqual(csv.split("\r\n").length, T.length + 1); console.log("ok marks and CSV:", csv.split("\r\n")[1].slice(0, 160));
    if (S) { fs.writeFileSync(S + "/live.json", JSON.stringify(T)); await page.screenshot({ path: S + "/2.png" }); await page.setViewportSize({ width: 375, height: 800 }); await page.emulateMedia({ colorScheme: "dark" }); await page.screenshot({ path: S + "/3.png" });
      console.log("sideways scroll on phone:", await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)); }
    await page.fill("#q", "zzqqxx notareview 99887"); await page.click("#go"); await page.waitForSelector("#status.error", { timeout: 60000 }); console.log("ok bad input:", await page.textContent("#status"));
  }
  assert.deepStrictEqual(errs, []); console.log("ok no page errors; PubMed requests that failed and were retried:", hiccups); await b.close();
})().catch(e => { console.error("FAILED", e.message); process.exit(1); });
