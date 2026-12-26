"""Compare the current ranking with and without a model's score. PROTOCOL.md has the rules.
python compare.py CACHE_DIR tuning          all combinations scored so far, cross-validated on the tuning updates
python compare.py CACHE_DIR test NAME       one combination, once, on the test updates (writes stage1_result.json)"""
import json, os, sys
import numpy as np
from sklearn.model_selection import GroupKFold
from score import TOP, split
from evaluate import fit, prob

KS = (10, 20, 50)


def attach(S, folder):
    """Keep the top 100 of each update and add the model's score as an eighth feature."""
    out = []
    for d in S:
        n = min(TOP, len(d["ids"])); s = {}
        if n:
            with open(f"{folder}/{d['update']}.json") as f: s = json.load(f)
        a = np.array([s[i] for i in d["ids"][:n]], float)
        out.append(dict(d, X=np.column_stack([d["X"][:n], a]) if n else np.zeros((0, d["X"].shape[1] + 1)), y=d["y"][:n], ai=a))
    return out


def hits(d, order=None):
    y = d["y"][:TOP] if order is None else d["y"][:TOP][order]
    return [int(y[:k].sum()) for k in KS]


def rank(p):
    return np.argsort(-p, kind="stable")


def share(S, H):
    return (np.array(H).sum(0) / sum(d["added"] for d in S)).round(3).tolist()


def gain_ci(S, A, B, n=2000):
    """Paired bootstrap over reviews: gain in the share of added trials in the top 20."""
    g = sorted({d["group"] for d in S}); at = {x: i for i, x in enumerate(g)}; T = np.zeros((len(g), 2)); j = KS.index(20)
    for d, a, b in zip(S, A, B): T[at[d["group"]]] += [b[j] - a[j], d["added"]]
    rng = np.random.default_rng(0); v = [x[0] / x[1] for x in (T[rng.integers(0, len(g), len(g))].sum(0) for _ in range(n))]
    return np.percentile(v, [2.5, 97.5]).round(3).tolist()


if __name__ == "__main__":
    folder = sys.argv[1] + "/ai/"; tune, test = split()
    if sys.argv[2] == "tuning":
        base = [hits(d) for d in tune]; print(f"{'top ' + '/'.join(map(str, KS)):52}{share(tune, base)}   {sum(d['added'] for d in tune)} added trials")
        for name in sorted(os.listdir(folder)):
            if any(len(d["ids"]) and not os.path.exists(f"{folder}{name}/{d['update']}.json") for d in tune): continue
            S = attach(tune, folder + name); P = [None] * len(S); g = [d["group"] for d in S]
            for tr, te in GroupKFold(5).split(g, groups=g):
                m = fit([S[i] for i in tr])
                for i in te: P[i] = prob(m, S[i])
            H = [hits(d, rank(p)) for d, p in zip(S, P)]
            print(f"{name:52}{share(S, H)} gain in top 20 {gain_ci(S, base, H)}   score alone {share(S, [hits(d, rank(d['ai'])) for d in S])}")
    else:
        name = sys.argv[3]; m = fit(attach(tune, folder + name)); S = attach(test, folder + name)
        A, B, C = [hits(d) for d in S], [hits(d, rank(prob(m, d))) for d in S], [hits(d, rank(d["ai"])) for d in S]; R = dict(chosen=name)
        for label, k in (("test, 2021 on", 2021), ("2024 on", 2024)):
            i = [j for j, d in enumerate(S) if d["year"] >= k]; pick = lambda x: [x[j] for j in i]; T = pick(S)
            R[label] = dict(updates=sum(d["added"] > 0 for d in T), added_trials=sum(d["added"] for d in T), top_k=KS, now=share(T, pick(A)), with_ai=share(T, pick(B)),
                            ai_score_alone=share(T, pick(C)), top_20_gain_ci=gain_ci(T, pick(A), pick(B)))
        r = R["test, 2021 on"]; R["passed"] = bool(r["with_ai"][1] - r["now"][1] >= 0.03 and r["top_20_gain_ci"][0] > 0)
        with open(os.path.dirname(os.path.abspath(__file__)) + "/stage1_result.json", "w") as f: json.dump(R, f, indent=1)
        print(json.dumps(R, indent=1))
