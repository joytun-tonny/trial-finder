"""Score each update's top 100 trials with one small ranking model. Safe to stop and restart.
Usage: python score.py CACHE_DIR MODEL_DIR title|question tuning|test [NUMBER_OF_UPDATES]
MODEL_DIR holds model_quantized.onnx (or model.onnx) and tokenizer.json. Scores go to CACHE_DIR/ai/."""
import csv, glob, gzip, json, os, sys, time
import xml.etree.ElementTree as ET
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import parse, text
from evaluate import HERE, cross_validate, fit, load, prob

TOP, WANT = 100, ("OBJECTIVES", "SELECTION CRITERIA", "ELIGIBILITY CRITERIA")


def split():
    """Tuning and test updates with their trials in the current ranking's order. The test ranking never saw the test updates."""
    D = load(); ids = {}
    with gzip.open(HERE + "/candidates.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f): ids.setdefault(r["update"], []).append(r["pmid"])
    with open(HERE + "/updates.csv", newline="") as f: names = [r["update"] for r in csv.DictReader(f)]
    for d, n in zip(D, names): d["update"], d["ids"] = n, np.array(ids.get(n, []))
    test = [d for d in D if d["year"] >= 2021]; g = {d["group"] for d in test}; tune = [d for d in D if d["year"] <= 2020 and d["group"] not in g]
    m = fit(tune)
    for S, P in ((tune, cross_validate(tune)), (test, [prob(m, d) for d in test])):
        for d, p in zip(S, P):
            k = np.argsort(-p, kind="stable"); d["ids"], d["X"], d["y"], d["p"] = d["ids"][k], d["X"][k], d["y"][k], p[k]
    return tune, test


def questions(cache):
    out = {}
    for f in glob.glob(cache + "/reviews/*.xml"):
        for a in ET.parse(f).getroot().findall("PubmedArticle"):
            part = [text(x) for x in a.findall(".//Article/Abstract/AbstractText") if (x.get("Label") or "").upper() in WANT]
            t = text(a.find(".//ArticleTitle")); out[a.findtext(".//PMID")] = dict(title=t, question=" ".join([t] + part))
    return out


if __name__ == "__main__":
    import onnxruntime as ort
    from tokenizers import Tokenizer
    cache, folder, kind, part = sys.argv[1:5]; S = split()[part == "test"]
    if len(sys.argv) > 5: S = S[: int(sys.argv[5])]
    with open(HERE + "/pairs.csv", newline="") as f: old = {p["old_version"]: p["old_pmid"] for p in csv.DictReader(f)}
    Q, need, rec = questions(cache), {i for d in S for i in d["ids"][:TOP]}, {}
    for f in glob.glob(cache + "/candidates/*.xml"):
        with open(f, encoding="utf-8") as h: rec.update({i: r["title"] + " " + r["abstract"] for i, r in parse(h.read()).items() if i in need})
    path = next(p for p in (folder + "/model_quantized.onnx", folder + "/model.onnx") if os.path.exists(p))
    o = ort.SessionOptions(); o.intra_op_num_threads = int(os.environ.get("THREADS", 4)); net = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(folder + "/tokenizer.json"); tok.enable_truncation(512, strategy="longest_first"); tok.no_padding()
    names, out = {i.name for i in net.get_inputs()}, f"{cache}/ai/{os.path.basename(os.path.normpath(folder))}_{kind}"; os.makedirs(out, exist_ok=True)
    n, t0 = 0, time.time()
    for d in S:
        file = f"{out}/{d['update']}.json"; ids = list(d["ids"][:TOP])
        if os.path.exists(file) or not ids: continue
        e = tok.encode_batch([(Q[old[d["update"]]][kind], rec[i]) for i in ids]); order = sorted(range(len(ids)), key=lambda k: len(e[k].ids)); s = {}
        for b in (order[i:i + 8] for i in range(0, len(order), 8)):   # similar lengths together, so little padding
            w = max(len(e[k].ids) for k in b); pad = lambda v: np.array([x + [0] * (w - len(x)) for x in v], np.int64)
            x = dict(input_ids=pad([e[k].ids for k in b]), attention_mask=pad([[1] * len(e[k].ids) for k in b]), token_type_ids=pad([e[k].type_ids for k in b]))
            z = net.run(None, {k: v for k, v in x.items() if k in names})[0].reshape(len(b), -1)[:, 0]
            s.update({ids[k]: round(float(v), 5) for k, v in zip(b, z)})
        with open(file + ".part", "w") as f: json.dump(s, f)
        os.replace(file + ".part", file); n += len(ids)
    print(os.path.basename(out), part, n, "trials,", round(n / (time.time() - t0), 1), "a second")
