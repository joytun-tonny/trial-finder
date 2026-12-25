"""Replay each past update with five start dates, using the files from download.py.
Writes candidates.csv.gz and updates.csv (the app's start date, used by evaluate.py) and start_dates.json.
Usage: python replay.py CACHE_DIR"""
import csv, datetime as dt, gzip, io, json, os, sys
from multiprocessing import Pool
import numpy as np
from core import FEATURES, MAX_LINKED, MAX_TITLE, features
from evaluate import START, cross_validate, summary

OFFSETS, HERE = (0, 6, 12, 18, 24), os.path.dirname(os.path.abspath(__file__))


def months_before(day, n):
    y, m = divmod(int(day[:4]) * 12 + int(day[5:7]) - 1 - n, 12)
    return str(dt.date(y, m + 1, min(int(day[8:]), 28)))


def load():
    from download import CACHE, records
    global reviews, rec, new, cache
    cache, reviews, rec, new = CACHE, records("reviews"), records("candidates"), records("new_references")


def replay(p):
    with open(f"{cache}/searches/{p['old_version']}_{p['new_version']}.json") as f: s = json.load(f)
    old, pub, hi, out = reviews[p["old_pmid"]], p["old_published"], p["day_before_update"], {}
    cited = set(old["refs"]); added = [i for i in reviews[p["new_pmid"]]["refs"] if i not in cited and i in new and new[i]["trial"] and new[i]["date"]]
    since = lambda n: sum(months_before(pub, n) <= new[i]["date"] <= hi for i in added)
    for n in OFFSETS:
        lo = months_before(pub, n); inside = lambda i: i in rec and lo <= rec[i]["date"] <= hi
        links = {i: k for i, k in s["links"] if inside(i)}; title = [i for i in s["title"] if inside(i)][:MAX_TITLE]
        ids = [i for i in dict.fromkeys(list(links)[:MAX_LINKED] + title) if rec[i]["trial"] and i not in cited and i != p["old_pmid"]]
        X = features(old["title"], old["abstract"], ids, rec, links, s["seeds"], set(title)) if ids else []
        # Rounded here so that evaluate.py sees the same numbers whether or not the data was just downloaded.
        out[n] = dict(update=p["old_version"], group=p["old_version"].split(".")[0], year=int(hi[:4]), ids=ids, X=np.round(np.array(X, float).reshape(len(ids), len(FEATURES)), 6),
                      y=np.array([i in set(added) for i in ids], int), added=since(n), added_24=since(24))
    return out


if __name__ == "__main__":
    load()
    with open(HERE + "/pairs.csv", newline="") as f:
        pairs = [p for p in csv.DictReader(f) if os.path.exists(f"{cache}/searches/{p['old_version']}_{p['new_version']}.json")]
    with Pool() as pool: R = pool.map(replay, pairs, chunksize=8)
    D = [r[START] for r in R]
    with open(HERE + "/updates.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["update", "year", "added_trials"]); w.writerows([d["update"], d["year"], d["added"]] for d in D)
    b = io.StringIO(); w = csv.writer(b, lineterminator="\n"); w.writerow(["update", "pmid", *FEATURES, "cited_by_update"])
    for d in D: w.writerows([d["update"], i, *(f"{x:g}" if x == int(x) else f"{x:.6f}" for x in row), y] for i, row, y in zip(d["ids"], d["X"], d["y"]))
    with open(HERE + "/candidates.csv.gz", "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as z: z.write(b.getvalue().encode())
    T = {}
    for n in OFFSETS:
        D = [r[n] for r in R]; P = cross_validate(D); a = summary(D, P, "added_24"); T[n] = dict(all_trials=a["added_trials"], found=a["listed"], top_20=a["top_k"][20], median_list=summary(D, P)["median_list"])
        print(n, "months before:", T[n])
    with open(HERE + "/start_dates.json", "w") as f: json.dump(T, f, indent=1)
