"""Inline results/results.json into the page (index.html) so it renders even where a fetch is blocked.
Usage: python -I build_page.py"""
import json, os, re
ROOT = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(ROOT, "index.html"); s = open(p).read()
data = json.dumps(json.load(open(os.path.join(ROOT, "results", "results.json"))), separators=(",", ":")).replace("</", "<\\/")
block = f'<script id="results-data" type="application/json">{data}</script>'
s = re.sub(r'<script id="results-data" type="application/json">.*?</script>', lambda m: block, s, flags=re.S) if 'id="results-data"' in s else s.replace("<div id=\"tip\"></div>", "<div id=\"tip\"></div>\n" + block)
open(p, "w").write(s); print("inlined", len(data), "bytes")
