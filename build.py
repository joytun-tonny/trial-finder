"""Copy the trained model into the page and write dist/trial-finder.html, one file that opens with a double-click."""
import json, os, re
R = os.path.dirname(os.path.abspath(__file__)); rd = lambda p: open(os.path.join(R, p), encoding="utf-8").read()
open(R + "/docs/model.js", "w").write("// Written by build.py from evaluation/model.json\nconst MODEL = " + json.dumps(json.loads(rd("evaluation/model.json"))) + ";\n")
h = rd("docs/index.html").replace('<link rel="stylesheet" href="style.css">', "<style>\n" + rd("docs/style.css") + "</style>")
h = re.sub(r'<script src="(\w+\.js)"></script>', lambda m: "<script>\n" + rd("docs/" + m[1]) + "</script>", h)
os.makedirs(R + "/dist", exist_ok=True); open(R + "/dist/trial-finder.html", "w", encoding="utf-8").write(h)
print("built dist/trial-finder.html", len(h) // 1024, "KB")
