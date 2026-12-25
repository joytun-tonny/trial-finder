"""Scoring used by the app, in Python. docs/core.js does the same sums; tests/ checks that they agree."""
import datetime as dt
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter

FEATURES = ["log_links", "link_share", "in_title_search", "sim_title", "sim_abstract", "indexed_rct", "log_candidates"]
MAX_LINKED, MAX_TITLE = 300, 50
STOP = set("the and for with was were are from that this than not but had has have been between among after before during "
           "into who which their its our can may all any both each more most other such study studies trial trials patients "
           "participants results methods background conclusion conclusions objective objectives group groups".split())
TOKEN = re.compile(r"[a-z][a-z0-9-]{2,}")


def text(node):
    return "".join(node.itertext()) if node is not None else ""


def parse(xml):
    """PubMed XML -> {pmid: record}."""
    out = {}
    for a in ET.fromstring(xml).findall("PubmedArticle"):
        title = text(a.find(".//ArticleTitle"))
        abstract = " ".join(text(x) for x in a.findall(".//Article/Abstract/AbstractText"))
        types = {x.text for x in a.findall(".//PublicationType")}
        e = next((x for x in a.findall("./PubmedData/History/PubMedPubDate") if x.get("PubStatus") == "entrez"), None)
        date = str(dt.date(*(int(e.findtext(k)) for k in ("Year", "Month", "Day")))) if e is not None else ""
        indexed = bool(types & {"Randomized Controlled Trial", "Controlled Clinical Trial"})
        both = title + " " + abstract
        worded = bool(re.search(r"\brandomi[sz]ed\b|\bplacebo\b", both, re.I))
        secondary = bool(types & {"Review", "Systematic Review", "Meta-Analysis", "Practice Guideline"}) or bool(
            re.search(r"\bprotocol\b|systematic review|meta-analy", title, re.I))
        out[a.findtext(".//PMID")] = dict(title=title, abstract=abstract, date=date, indexed=indexed,
                                          trial=(indexed or worded) and not secondary,
                                          retracted="Retracted Publication" in types)
    return out


def tokens(s):
    return [t for t in TOKEN.findall(s.lower()) if t not in STOP]


def vector(s, idf):
    v = {t: (1 + math.log(n)) * idf.get(t, 0) for t, n in Counter(tokens(s)).items()}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1
    return {t: x / norm for t, x in v.items()}


def cosine(a, b):
    if len(b) < len(a):
        a, b = b, a
    return sum(x * b.get(t, 0) for t, x in a.items())


def features(review_title, review_abstract, ids, records, links, seeds, title_hits):
    docs = [records[i]["title"] + " " + records[i]["abstract"] for i in ids]
    df = Counter(t for d in docs for t in set(tokens(d)))
    idf = {t: math.log((len(docs) + 1) / (n + 1)) + 1 for t, n in df.items()}
    vt, va = vector(review_title, idf), vector(review_title + " " + review_abstract, idf)
    rows = []
    for i, d in zip(ids, docs):
        v, k = vector(d, idf), links.get(i, 0)
        rows.append([math.log1p(k), k / seeds, float(i in title_hits), cosine(v, vt), cosine(v, va),
                     float(records[i]["indexed"]), math.log1p(len(ids))])
    return rows


def score(row, model):
    z = model["intercept"] + sum(c * (x - m) / s for x, c, m, s in zip(row, model["coef"], model["mean"], model["scale"]))
    return 1 / (1 + math.exp(-z))
