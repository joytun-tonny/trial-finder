"""Train the ranking and measure it on past Cochrane updates. Needs no download: reads candidates.csv.gz and updates.csv.
python evaluate.py           writes results.json and model.json
python evaluate.py --check   fails if the saved files no longer match what the data gives"""
import csv, gzip, io, json, os, sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from core import FEATURES

START, KS = 12, (10, 20, 50, 100)   # START: months before publication, same as MONTHS_BEFORE in docs/app.js
HERE = os.path.dirname(os.path.abspath(__file__))


def fit(S):
    S = [d for d in S if len(d["y"])]
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(np.vstack([d["X"] for d in S]), np.concatenate([d["y"] for d in S]))


def prob(m, d):
    return m.predict_proba(d["X"])[:, 1] if len(d["y"]) else np.zeros(0)


def cross_validate(D):
    """Score each update with a model that never saw any version of that review."""
    P, g = [None] * len(D), np.array([d["group"] for d in D])
    for tr, te in GroupKFold(5).split(g, groups=g):
        m = fit([D[i] for i in tr])
        for i in te: P[i] = prob(m, D[i])
    return P


def summary(D, P, base="added"):
    S = [(d, p) for d, p in zip(D, P) if d[base]]; G = np.array([d[base] for d, _ in S]); tot = np.array([d["y"].sum() for d, _ in S])
    H = {k: np.array([d["y"][np.argsort(-p, kind="stable")[:k]].sum() if len(p) else 0 for d, p in S]) for k in KS}
    rng = np.random.default_rng(0); B = [rng.integers(0, len(S), len(S)) for _ in range(1000)]
    ci = lambda h: np.percentile([h[i].sum() / G[i].sum() for i in B], [2.5, 97.5]).round(3).tolist()
    return dict(updates=len(S), added_trials=int(G.sum()), listed=round(tot.sum() / G.sum(), 3), listed_ci=ci(tot), top_k={k: round(H[k].sum() / G.sum(), 3) for k in KS},
                top_20_ci=ci(H[20]), any_in_top_10=round(float((H[10] > 0).mean()), 3), median_list=float(np.median([len(p) for _, p in S])))


def load():
    with open(HERE + "/updates.csv", newline="") as f:
        D = {r["update"]: dict(group=r["update"].split(".")[0], year=int(r["year"]), added=int(r["added_trials"]), X=[], y=[]) for r in csv.DictReader(f)}
    with gzip.open(HERE + "/candidates.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f): D[r["update"]]["X"].append([float(r[k]) for k in FEATURES]); D[r["update"]]["y"].append(int(r["cited_by_update"]))
    for d in D.values(): d["X"], d["y"] = np.array(d["X"], float).reshape(len(d["y"]), len(FEATURES)), np.array(d["y"], int)
    return list(D.values())


def evaluate(D):
    P = cross_validate(D); late = [d for d in D if d["year"] >= 2021]; lg = {d["group"] for d in late}
    m = fit([d for d in D if d["year"] <= 2020 and d["group"] not in lg]); p, y = np.concatenate(P), np.concatenate([d["y"] for d in D])
    res = {"app": summary(D, P), "links only": summary(D, [d["X"][:, 0] for d in D]), "text similarity only": summary(D, [d["X"][:, 4] for d in D]),
           "trained to 2020, tested 2021+": summary(late, [prob(m, d) for d in late]),
           "bands": {n: dict(trials=int(k.sum()), cited=round(float(y[k].mean()), 3)) for n, k in
                     (("long shot", p < .05), ("possible", (p >= .05) & (p < .3)), ("strong", p >= .3))}}
    s, l = fit(D)
    return res, dict(features=FEATURES, mean=s.mean_.tolist(), scale=s.scale_.tolist(), coef=l.coef_[0].tolist(), intercept=float(l.intercept_[0]))


def close(a, b, tol):
    if isinstance(a, dict): return a.keys() == b.keys() and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, list): return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    return a == b if isinstance(a, str) else abs(a - b) <= tol


if __name__ == "__main__":
    res, model = evaluate(load()); res = json.loads(json.dumps(res))
    if "--check" in sys.argv:
        with open(HERE + "/results.json") as f, open(HERE + "/model.json") as g: ok = close(res, json.load(f), 0.0021) and close(model, json.load(g), 1e-3)
        print("saved results match the data" if ok else "MISMATCH: run evaluate.py and rebuild"); sys.exit(not ok)
    with open(HERE + "/results.json", "w") as f: json.dump(res, f, indent=1)
    with open(HERE + "/model.json", "w") as f: json.dump(model, f, indent=1)
    print(json.dumps(res, indent=1))
