"""Replay past Cochrane updates: would the app have found the trials the update went on to cite?
Compares start dates 0-24 months before the old version was published, then trains the model for the one the app uses.
Usage: python evaluate.py CACHE_DIR"""
import datetime as dt, glob, json, os, sys
from multiprocessing import Pool
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from core import FEATURES, MAX_LINKED, MAX_TITLE, features, parse

START = 12                      # months before publication; the app's default (MONTHS_BEFORE in docs/app.js)
OFFSETS, KS = (0, 6, 12, 18, 24), (10, 20, 50, 100)
W = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))


def rd(p):
    with open(os.path.join(W, p), encoding="utf-8") as f: return json.load(f)


def load():
    global refs, revs, rec, new
    refs, revs, rec, new = rd("refs.json")["ref"], rd("rev.json"), {}, {}
    for d, o in (("cand", rec), ("cand2", rec), ("cand3", rec), ("newref", new)):
        for f in glob.glob(f"{W}/{d}/*.xml"): o.update(parse(open(f, encoding="utf-8").read()))


def months_before(day, n):
    y, m = divmod(int(day[:4]) * 12 + int(day[5:7]) - 1 - n, 12)
    return str(dt.date(y, m + 1, min(int(day[8:]), 28)))


def replay(f):
    q = rd("nb24/" + f); a, b = q["a"], q["b"]; old = set(refs[a]); out = {}
    gold = {i for i in set(refs[b]) - old if i in new and new[i]["trial"] and new[i]["date"]}
    for n in OFFSETS:
        lo = months_before(q["pub"], n); ok = lambda r: lo <= r["date"] <= q["hi"]
        links = {i: k for i, k in q["links"] if i in rec and ok(rec[i])}
        title = [i for i in q["title"] if i in rec and ok(rec[i])][:MAX_TITLE]
        ids = [i for i in dict.fromkeys(list(links)[:MAX_LINKED] + title) if rec[i]["trial"] and i not in old]
        X = np.array(features(revs[a]["title"], revs[a]["abs"], ids, rec, links, q["seeds"], set(title))) if ids else np.zeros((0, len(FEATURES)))
        out[n] = dict(g=a.split(".")[0], year=int(q["hi"][:4]), y=np.array([i in gold for i in ids], int), X=X, dates=[rec[i]["date"] for i in ids],
                      pub=q["pub"], n_window=sum(ok(new[i]) for i in gold), n_pub=sum(q["pub"] <= new[i]["date"] <= q["hi"] for i in gold),
                      n_all=sum(months_before(q["pub"], 24) <= new[i]["date"] <= q["hi"] for i in gold))
    return out


def fit(S):
    S = [d for d in S if len(d["y"])]
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(np.vstack([d["X"] for d in S]), np.concatenate([d["y"] for d in S]))


def prob(m, d): return m.predict_proba(d["X"])[:, 1] if len(d["y"]) else np.zeros(0)


def summary(D, P, base="n_window"):
    S = [(d, p) for d, p in zip(D, P) if d[base]]; G = np.array([d[base] for d, _ in S]); tot = np.array([d["y"].sum() for d, _ in S])
    H = {k: np.array([d["y"][np.argsort(-p, kind="stable")[:k]].sum() if len(p) else 0 for d, p in S]) for k in KS}; rng = np.random.default_rng(0)
    B = [rng.integers(0, len(S), len(S)) for _ in range(1000)]; ci = lambda h: np.percentile([h[i].sum() / G[i].sum() for i in B], [2.5, 97.5]).round(3).tolist()
    return dict(updates=len(S), added_trials=int(G.sum()), listed=round(tot.sum() / G.sum(), 3), listed_ci=ci(tot), top_k={k: round(H[k].sum() / G.sum(), 3) for k in KS},
                top_20_ci=ci(H[20]), any_in_top_10=round(float((H[10] > 0).mean()), 3), median_list=float(np.median([len(p) for _, p in S])))


if __name__ == "__main__":
    load(); files = sorted(os.listdir(W + "/nb24"))
    with Pool() as pool: R = pool.map(replay, files, chunksize=8)
    g = np.array([r[0]["g"] for r in R]); res = {"updates_replayed": len(R), "start_dates": {}}
    for n in OFFSETS:
        D = [r[n] for r in R]; P = [None] * len(D)
        for tr, te in GroupKFold(5).split(g, groups=g):
            m = fit([D[i] for i in tr])
            for i in te: P[i] = prob(m, D[i])
        res["start_dates"][n] = dict(own_window=summary(D, P), of_all_trials_since_24_months_before=summary(D, P, "n_all"))
        if n != START: continue
        res["app"] = summary(D, P); res["links only"] = summary(D, [d["X"][:, 0] for d in D]); res["text similarity only"] = summary(D, [d["X"][:, 4] for d in D])
        late = [d for d in D if d["year"] >= 2021]; lg = {d["g"] for d in late}
        m = fit([d for d in D if d["year"] <= 2020 and d["g"] not in lg]); res["trained to 2020, tested 2021+"] = summary(late, [prob(m, d) for d in late])
        p, y = np.concatenate(P), np.concatenate([d["y"] for d in D])
        res["bands"] = {f"{a}-{b}": dict(n=int(((p >= a) & (p < b)).sum()), cited=round(float(y[(p >= a) & (p < b)].mean()), 3)) for a, b in ((0, .05), (.05, .3), (.3, 1.01))}
        s, l = fit(D)
        json.dump(dict(features=FEATURES, mean=s.mean_.tolist(), scale=s.scale_.tolist(), coef=l.coef_[0].tolist(), intercept=float(l.intercept_[0])), open(HERE + "/model.json", "w"), indent=1)
    json.dump(res, open(HERE + "/results.json", "w"), indent=1)
    for n, s in res["start_dates"].items():
        a, w = s["of_all_trials_since_24_months_before"], s["own_window"]
        print(f"start {n:2} months before: finds {a['listed']:.3f} of all {a['added_trials']} | in its own window {w['listed']:.3f} of {w['added_trials']} | top 20 {a['top_k'][20]:.3f} of all | median list {w['median_list']:.0f}")
    for k in ("app", "links only", "text similarity only", "trained to 2020, tested 2021+", "bands"): print(k, json.dumps(res[k]))
