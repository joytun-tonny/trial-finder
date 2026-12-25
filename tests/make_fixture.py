"""Made-up PubMed records plus the scores core.py gives them. The browser test must get the same scores."""
import json, os, random, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/../evaluation")
from core import features, parse, pick_seeds, score, title_query
random.seed(7); words = "nicotine catheter exercise depression placebo vitamin infant stroke randomised COVID-19 dose-finding x-ray blood pressure pain β-blocker naïve control weekly outcome".split()
def art(i):
    t = " ".join(random.choices(words, k=8)).capitalize() + random.choice([".", ": study protocol.", " &amp; <i>quality</i> of life."])
    pt = random.choice(["Randomized Controlled Trial", "Journal Article", "Systematic Review", "Retracted Publication"])
    ab = "".join(f"<AbstractText Label='{l}'>{' '.join(random.choices(words, k=25))}. RR 0.{i}</AbstractText>" for l in ("METHODS", "RESULTS"))
    return f"<PubmedArticle><MedlineCitation><PMID Version='1'>{i}</PMID><Article><Journal><Title>J</Title></Journal><ArticleTitle>{t}</ArticleTitle><Abstract>{ab}</Abstract><PublicationTypeList><PublicationType>{pt}</PublicationType></PublicationTypeList></Article></MedlineCitation><PubmedData><History><PubMedPubDate PubStatus='entrez'><Year>2021</Year><Month>{i % 12 + 1}</Month><Day>{i % 28 + 1}</Day></PubMedPubDate></History></PubmedData></PubmedArticle>"
xml = "<PubmedArticleSet>" + "".join(art(i) for i in range(1, 61)) + "</PubmedArticleSet>"
rec = parse(xml); ids = [i for i in rec if rec[i]["trial"]]; links = {i: random.randint(1, 30) for i in ids[::2]}; hits = ids[::3]
rv = dict(title="Nicotine for depression after stroke.", abstract="Randomised trials of nicotine and exercise in stroke, naïve and COVID-19.")
TITLES = ["Electronic cigarettes for smoking cessation.", "Pharmacotherapy for hypertension in adults 60 years or older.", "Clinically-indicated replacement versus routine replacement of peripheral venous catheters.",
          "Buffered solutions versus 0.9% saline for resuscitation in critically ill adults and children.", "Beta-blockers (β-blockers) for Ménière's disease: a network meta-analysis.", "Self management for patients with chronic obstructive pulmonary disease."]
m = json.load(open(H + "/../evaluation/model.json"))
json.dump(dict(titles=[[t, title_query(t)] for t in TITLES], seed_picks=[[n, pick_seeds(list(range(n)))] for n in (5, 60, 61, 203)], xml=xml, review=rv, ids=ids, links=links, hits=hits, seeds=31, records={i: {k: rec[i][k] for k in ("title", "date", "trial", "indexed", "retracted")} for i in rec},
               scores=[score(r, m) for r in features(rv["title"], rv["abstract"], ids, rec, links, 31, set(hits))]), open(H + "/fixture.json", "w"))
print(len(rec), "records", len(ids), "trials")
