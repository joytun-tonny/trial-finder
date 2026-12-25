"""Scoring used by the app, in Python. docs/core.js does the same sums; tests/ checks that they agree."""
import datetime as dt
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter

FEATURES = ["log_links", "link_share", "in_title_search", "sim_title", "sim_abstract", "indexed_rct", "log_candidates"]
MAX_SEEDS, MAX_LINKED, MAX_TITLE = 60, 300, 50
TRIAL = ("(randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR randomised[tiab] "
         "OR placebo[tiab])")
DROP = set("a an the of for in on to and or with without versus vs from by at as after before during among people person persons "
           "patients patient adults adult children child treatment treating treatments therapy therapies intervention interventions "
           "management managing preventing prevention prevent improving reducing use using effect effects effectiveness other "
           "different types type their who are is being having compared based any all non".split())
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
                                          refs=list(dict.fromkeys(x.text for x in a.findall("./PubmedData/ReferenceList//ArticleId")
                                                                  if x.get("IdType") == "pubmed" and (x.text or "").isdigit())),
                                          trial=(indexed or worded) and not secondary,
                                          retracted="Retracted Publication" in types)
    return out


def title_query(title):
    t = re.sub(r"\([^)]*\)", " ", re.sub(r"[^\w\s\-:()/,]", " ", title.rstrip(".").lower(), flags=re.A))
    parts = [[w for w in re.findall(r"[a-z0-9][a-z0-9-]+", p) if w not in DROP] for p in re.split(
        r"\b(?:for|versus|vs|in|on|after|during|to|with|among|following|from|undergoing|by)\b|:", t)]
    return " AND ".join("(" + " ".join(p) + ")" for p in [p for p in parts if p][:3])


def pick_seeds(refs):
    return refs if len(refs) <= MAX_SEEDS else [refs[i * len(refs) // MAX_SEEDS] for i in range(MAX_SEEDS)]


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
