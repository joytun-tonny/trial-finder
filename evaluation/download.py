"""Download everything the replay needs from PubMed. Takes 45-90 minutes, because PubMed allows three requests a second.
Safe to stop and restart. Usage: python download.py CACHE_DIR [NUMBER_OF_UPDATES]"""
import csv, http.client, json, os, sys, threading, time, urllib.parse, urllib.request
import datetime as dt
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from core import MAX_TITLE, TRIAL, parse, pick_seeds, title_query

API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
HERE, CACHE = os.path.dirname(os.path.abspath(__file__)), sys.argv[1]
PER_SEARCH = 500                    # similar papers whose records are fetched, so shorter windows can be replayed too
lock, last = threading.Lock(), [0.0]


def pubmed(path, params, ok):
    data = urllib.parse.urlencode(params + [("tool", "trial-finder")]).encode()
    for attempt in range(7):
        with lock:
            time.sleep(max(0, 0.36 - (time.time() - last[0]))); last[0] = time.time()
        try:
            with urllib.request.urlopen(API + path, data, timeout=120) as r: body = r.read().decode("utf-8")
            if ok in body: return body
        except (OSError, http.client.HTTPException, UnicodeDecodeError):   # refused, timed out or cut short: try again
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError("PubMed kept failing on " + path)


def save(path, text):
    with open(path + ".part", "w", encoding="utf-8") as f: f.write(text)
    os.replace(path + ".part", path)


def fetch(ids, folder):
    """Save records in files of 200 and skip those already there."""
    folder = os.path.join(CACHE, folder); os.makedirs(folder, exist_ok=True); have = set()
    for f in os.listdir(folder):
        if f.endswith(".ids"):
            with open(os.path.join(folder, f)) as h: have |= set(h.read().split())
    todo = sorted(set(ids) - have, key=int); chunks = [todo[i:i + 200] for i in range(0, len(todo), 200)]

    def one(c):
        x = pubmed("efetch.fcgi", [("db", "pubmed"), ("retmode", "xml"), ("id", ",".join(c))], "</PubmedArticleSet>")
        save(f"{folder}/{c[0]}-{c[-1]}.xml", x); save(f"{folder}/{c[0]}-{c[-1]}.ids", " ".join(c))
    with ThreadPoolExecutor(3) as e: list(e.map(one, chunks))
    print(folder, len(set(ids)), "records", flush=True)


def records(folder):
    out, folder = {}, os.path.join(CACHE, folder)
    for f in sorted(os.listdir(folder)):
        if f.endswith(".xml"):
            with open(os.path.join(folder, f), encoding="utf-8") as h: out.update(parse(h.read()))
    return out


def esearch(term, most, lo, hi):
    b = pubmed("esearch.fcgi", [("db", "pubmed"), ("retmode", "json"), ("sort", "relevance"), ("retmax", most), ("datetype", "edat"),
                                ("mindate", lo.replace("-", "/")), ("maxdate", hi.replace("-", "/")), ("term", term)], '"esearchresult"')
    r = json.loads(b, strict=False)["esearchresult"]; return int(r.get("count", 0)), r.get("idlist", [])


def search(p, reviews):
    path = f"{CACHE}/searches/{p['old_version']}_{p['new_version']}.json"
    if os.path.exists(path): return
    old, pub, hi = reviews[p["old_pmid"]], p["old_published"], p["day_before_update"]
    lo = str(dt.date.fromisoformat(pub) - dt.timedelta(days=731)); seeds = [p["old_pmid"]] + pick_seeds(old["refs"])
    term = f'({TRIAL} NOT (systematic review[pt] OR meta-analysis[pt])) AND ("{lo.replace("-", "/")}"[edat] : "{hi.replace("-", "/")}"[edat])'
    x = pubmed("elink.fcgi", [("dbfrom", "pubmed"), ("db", "pubmed"), ("linkname", "pubmed_pubmed"), ("cmd", "neighbor"), ("term", term)]
               + [("id", i) for i in seeds], "</eLinkResult>")
    links = Counter()
    for s in ET.fromstring(x).findall("LinkSet"): links.update({i.text for i in s.findall("LinkSetDb/Link/Id")} - {s.findtext("IdList/Id")})
    title, q = [], title_query(old["title"])
    if q:
        q = f"({q}) AND {TRIAL} NOT (systematic review[pt] OR meta-analysis[pt] OR review[pt] OR protocol[ti])"
        if esearch(q, 0, "1950-01-01", pub)[0] >= 5: title = esearch(q, 200, lo, hi)[1]
    save(path, json.dumps(dict(seeds=len(seeds), links=links.most_common(), title=title)))


if __name__ == "__main__":
    with open(HERE + "/pairs.csv", newline="") as f: pairs = list(csv.DictReader(f))
    if len(sys.argv) > 2: pairs = pairs[:: max(1, len(pairs) // int(sys.argv[2]))][: int(sys.argv[2])]
    os.makedirs(CACHE + "/searches", exist_ok=True)
    fetch([p[k] for p in pairs for k in ("old_pmid", "new_pmid")], "reviews"); reviews = records("reviews")
    fetch([i for p in pairs for i in set(reviews[p["new_pmid"]]["refs"]) - set(reviews[p["old_pmid"]]["refs"])], "new_references")
    def attempt(p):
        try: search(p, reviews); return True
        except (RuntimeError, ValueError, ET.ParseError) as e: print("will retry", p["old_version"], e, flush=True); return False
    left = pairs
    for _ in range(3):
        with ThreadPoolExecutor(3) as e: done = list(e.map(attempt, left))
        left = [p for p, ok in zip(left, done) if not ok]; print("searched", len(pairs) - len(left), "of", len(pairs), flush=True)
        if not left: break
    else: sys.exit("Some searches kept failing. Run this again later; it carries on where it stopped.")
    ids = set()
    for p in pairs:
        with open(f"{CACHE}/searches/{p['old_version']}_{p['new_version']}.json") as f: s = json.load(f)
        ids |= {i for i, _ in s["links"][:PER_SEARCH]} | set(s["title"][:3 * MAX_TITLE])
    fetch(ids, "candidates")
