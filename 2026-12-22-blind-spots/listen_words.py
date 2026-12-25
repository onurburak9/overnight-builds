"""python listen_words.py: how often the word list in handoff_listen.py is right on typed remarks, set by set. Writes nothing."""
import glob, json, sys
from handoff_listen import goes_on
for f in sys.argv[1:] or ["listen/ordinary.json", "listen/remarks.json", *sorted(glob.glob("listen/fresh*.json"))]:
    R = json.load(open(f))
    for lab in ("go", "stop"):
        x = [r["say"] for r in R if r["label"] == lab]; miss = [s for s in x if goes_on(s) != (lab == "go")]
        print(f, lab, f"{len(x) - len(miss)} of {len(x)}", miss)
