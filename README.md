# Trial Finder

Give it a published systematic review. It lists newer randomized trials that may belong in it, best matches first.

It is one static web page. There is no server, API key or language model, and it runs in the browser against PubMed's public API.

**Try it:** https://joytun-tonny.github.io/trial-finder/ (or download `dist/trial-finder.html` and open it in a browser).

## Does it work?
Tested by replaying past Cochrane updates: given only the old version and the trials in PubMed before the update came out, does it
list the trials the update went on to cite? 269 updates cited at least one new trial, 3,786 in all.

| | Added trials found |
|---|---|
| Anywhere in the list | **77%** (95% CI 72-81%) |
| In the top 50 | 53% |
| In the top 20 | **36%** (32-40%) |
| At least one in the top 10 | 91% of updates |

| Ranking method | Found in the top 20 |
|---|---|
| Text similarity only | 24% |
| Number of similar cited papers only | 33% |
| **This model** (cross-validated by review) | **36%** |
| This model, trained up to 2020 and tested on 2021 onwards | 34% |

Most of the gain comes from starting with the papers a review cites. The trained model adds only a little to that.

### Why it starts a year before publication
Reviews stop searching months before they come out, so trials from that gap are easily missed. The same updates were replayed with
five start dates. The share is of all 4,019 trials added from 24 months before publication onwards.

| Start before publication | Trials found | In the top 20 | Median list length |
|---|---|---|---|
| 0 months (first release) | 58% | 30% | 133 |
| 6 months | 67% | 33% | 150 |
| **12 months (default)** | **72%** | **34%** | **172** |
| 18 months | 75% | 33% | 187 |
| 24 months | 75% | 33% | 203 |

## How it works
1. Look up the review and the papers it cites in PubMed.
2. Take the review and up to 60 cited papers, and ask PubMed for similar papers added since a year before the review came out.
3. Also search PubMed using the review's title.
4. Keep papers that look like randomized trials and that the review does not already cite (up to 300 similar papers, plus 50 from the title search).
5. Rank them with logistic regression on seven features: how many cited papers point to the trial (count and share), title-search
   match, text similarity to the review's title and abstract, whether PubMed indexes it as a trial, and list length.

## Where it fails
- **It misses about one trial in four.** It cannot replace a full search.
- It covers PubMed only: no Embase, CENTRAL, trial registries or unpublished work.
- It can drift to a neighbouring topic. For "Exercise for depression" (2013), the top suggestion is a trial of talking therapy.
- Reviews with few linked references in PubMed work less well; the page warns about this.
- Broad reviews hit the 300-paper limit; the page says when this happens.
- "Cited by the update" is a stand-in for "included". Some cited trials were looked at and excluded.
- Testing covered Cochrane reviews that were updated between 2013 and 2026 and matched in the earlier dataset. Other reviews may differ.
- PubMed's similar-paper lists are from today, not from the date of each past update, so the replay is close but not exact.
- It does not judge trial quality, and it is not medical advice.

## Related work
Trial2rev, later renamed ES3, suggested trials for review updates using machine learning and crowd-sourcing
(doi:10.1093/jamiaopen/ooy062). It has not been compared head to head with this tool.

## Files
| Path | What it is |
|---|---|
| `docs/` | The page: `core.js` ranks, `search.js` talks to PubMed, `app.js` is the interface |
| `evaluation/core.py` | The same ranking in Python |
| `evaluation/evaluate.py` | Trains the model and writes `results.json` and `model.json` |
| `tests/` | Checks that Python and the page give the same scores |
| `build.py` | Puts everything into one file in `dist/` |

Run the tests with `node tests/test.js` (add `--live` for a real PubMed search); they need Playwright.
`python evaluation/evaluate.py FOLDER` re-runs the evaluation (`pip install -r evaluation/requirements.txt`). It needs a folder of
PubMed records whose download scripts are not in this repository yet, so for now the numbers cannot be reproduced from here alone.
