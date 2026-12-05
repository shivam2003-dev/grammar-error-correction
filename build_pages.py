"""Build the static GitHub Pages demo (docs/): the real frontend replaying saved /correct responses."""
import json
import os
import re
import shutil

from app import app

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(ROOT, "docs")
os.makedirs(DOCS, exist_ok=True)
client = app.test_client()

html = client.get("/").get_data(as_text=True)
examples = re.findall(r'data-example="([^"]+)"', html)
saved = {}
for text in examples:
    for mode in ("hybrid", "hybrid_noguard", "model", "rule"):
        saved[mode + "|" + text] = client.post("/correct", json={"text": text, "mode": mode}).get_json()

for sub in ("css", "js"):
    shutil.copytree(os.path.join(ROOT, "static", sub), os.path.join(DOCS, sub), dirs_exist_ok=True)
with open(os.path.join(DOCS, "js", "demo_data.js"), "w", encoding="utf-8") as fh:
    fh.write("window.GEC_STATIC_DEMO = " + json.dumps(saved, ensure_ascii=False) + ";\n")

html = html.replace("/static/css/style.css", "css/style.css")
html = html.replace('<script src="/static/js/app.js"></script>',
                    '<script src="js/demo_data.js"></script>\n  <script src="js/app.js"></script>')
html = html.replace('<p class="lede">', '<p class="lede"><strong>Static demo.</strong> GitHub Pages cannot run Python, so the example '
                    'buttons replay responses recorded from the real Flask API. ', 1)
with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as fh:
    fh.write(html)
open(os.path.join(DOCS, ".nojekyll"), "w").close()
print("Built", DOCS, "with", len(saved), "saved responses")
