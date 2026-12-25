"""Replay past Cochrane updates: would the app have found the trials the update went on to cite?
Usage: python evaluate.py CACHE_DIR   (CACHE_DIR = working folder of the evidence-watch scripts)"""
import glob, json, os, sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from core import FEATURES, MAX_LINKED, MAX_TITLE, features, parse

W = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
rd = lambda p: json.load(open(os.path.join(W, p)))
refs, revs = rd("refs.json")["ref"], rd("rev.json")
rec, new = {}, {}
for d, o in (("cand", rec), ("cand2", rec), ("newref", new)):
    for f in glob.glob(f"{W}/{d}/*.xml"): o.update(parse(open(f, encoding="utf-8").read()))
D = []
for f in sorted(os.listdir(W + "/nb")):
    q, nb = rd("tr/" + f), rd("nb/" + f); a, b = q["a"], q["b"]
    if not (refs[a] and refs[b]): continue
    old, inwin = set(refs[a]), lambda r: r["date"] and q["lo"] <= r["date"] <= q["hi"]
    gold = {i for i in set(refs[b]) - old if i in new and new[i]["trial"] and inwin(new[i])}
    links = dict(nb["links"]); top = [i for i, _ in nb["links"][:MAX_LINKED]]
    title = q["ids"][:MAX_TITLE] if q["used"] == "full" else []
    ids = [i for i in dict.fromkeys(top + title) if i in rec and rec[i]["trial"] and inwin(rec[i]) and i not in old]
    X = np.array(features(revs[a]["title"], revs[a]["abs"], ids, rec, links, nb["seeds"], set(title))) if ids else np.zeros((0, len(FEATURES)))
    D.append(dict(g=a.split(".")[0], year=int(q["hi"][:4]), gold=gold, ids=ids, X=X, y=np.array([i in gold for i in ids], int),
                  allfound=len(gold & (set(links) | set(q["ids"]))), order=title))
g = np.array([d["g"] for d in D])
fit = lambda S: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(np.vstack([d["X"] for d in S]), np.concatenate([d["y"] for d in S]))
for tr, te in GroupKFold(5).split(g, groups=g):
    m = fit([D[i] for i in tr if len(D[i]["ids"])])
    for i in te: D[i]["p"] = m.predict_proba(D[i]["X"])[:, 1] if len(D[i]["ids"]) else np.zeros(0)
late = [d for d in D if d["year"] >= 2021]; lg = {d["g"] for d in late}
m = fit([d for d in D if d["year"] <= 2020 and d["g"] not in lg and len(d["ids"])])
for d in late: d["pl"] = m.predict_proba(d["X"])[:, 1] if len(d["ids"]) else np.zeros(0)
KS = (10, 20, 50, 100)
def summary(S, key):
    S = [d for d in S if d["gold"]]; n = sum(len(d["gold"]) for d in S); H = {}
    for k in KS:
        H[k] = np.array([d["y"][np.argsort(-key(d), kind="stable")[:k]].sum() if len(d["ids"]) else 0 for d in S])
    tot, G = np.array([d["y"].sum() for d in S]), np.array([len(d["gold"]) for d in S]); rng = np.random.default_rng(0)
    bs = [(lambda i: tot[i].sum() / G[i].sum())(rng.integers(0, len(S), len(S))) for _ in range(1000)]
    b20 = [(lambda i: H[20][i].sum() / G[i].sum())(rng.integers(0, len(S), len(S))) for _ in range(1000)]
    return dict(updates=len(S), added_trials=n, shown_recall=round(tot.sum() / n, 3), shown_recall_ci=np.percentile(bs, [2.5, 97.5]).round(3).tolist(),
                recall_at={k: round(H[k].sum() / n, 3) for k in KS}, recall_at_20_ci=np.percentile(b20, [2.5, 97.5]).round(3).tolist(),
                median_update_recall=round(float(np.median(tot / G)), 3), precision_at_10=round(float(np.mean([h / min(10, max(1, len(d["ids"]))) for h, d in zip(H[10], S)])), 3),
                at_least_one_in_top_10=round(float((H[10] > 0).mean()), 3), median_list_length=float(np.median([len(d["ids"]) for d in S])))
sc = {"model (cross-validated)": summary(D, lambda d: d["p"]), "links only": summary(D, lambda d: d["X"][:, 0] if len(d["ids"]) else d["p"]),
      "text similarity only": summary(D, lambda d: d["X"][:, 4] if len(d["ids"]) else d["p"]),
      "model (trained to 2020, tested 2021+)": summary(late, lambda d: d["pl"])}
G = sum(len(d["gold"]) for d in D)
sc["title search alone"] = dict(shown_recall=round(sum(len(d["gold"] & set(d["order"])) for d in D) / G, 3))
sc["search ceiling with no display limit"] = round(sum(d["allfound"] for d in D) / G, 3)
nog = [d for d in D if not d["gold"]]; sc["updates_that_added_no_trials"] = dict(n=len(nog), median_list_length=float(np.median([len(d["ids"]) for d in nog])))
F = fit([d for d in D if len(d["ids"])]); s, l = F[0], F[1]
json.dump(dict(features=FEATURES, mean=s.mean_.tolist(), scale=s.scale_.tolist(), coef=l.coef_[0].tolist(), intercept=float(l.intercept_[0])), open(HERE + "/model.json", "w"), indent=1)
json.dump(sc, open(HERE + "/results.json", "w"), indent=1)
P, Y = np.concatenate([d["p"] for d in D]), np.concatenate([d["y"] for d in D])
print(json.dumps(sc, indent=1)); print(dict(zip(FEATURES, l.coef_[0].round(2))))
for a, b in ((0, .05), (.05, .15), (.15, .3), (.3, .5), (.5, 1.01)):
    k = (P >= a) & (P < b); print(f"score {a}-{b}: n={k.sum()} actually added {Y[k].mean():.2f}")
