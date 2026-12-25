# How often would the agent wait for a touch that never comes? python3 bench/wait.py
import json, re
A = re.compile(r"^(he|him|she|her|this|that|here|there|these|those)(['’].*)?$"); B = re.compile(r"^(this|that|here|there|these|those)$")
for f in ("dev", "heldout"):
    D = [json.loads(l) for l in open(f"bench/{f}.jsonl")]
    for name, need in (("every pointing word", lambda w: sum(bool(A.match(x)) for x in w)), ("here/there/this + first he/him", lambda w: sum(bool(B.match(x)) for x in w) + any(re.match(r"^(he|him|she|her)", x) for x in w)), ("here/there/this only", lambda w: sum(bool(B.match(x)) for x in w)), ("any pointing word, no touch at all", lambda w: int(any(A.match(x) for x in w)))):
        waits = caught = one = 0
        for d in D:
            n = sum(1 for r in d["refs"] if r["tap"]) + len(d["extra_taps"]); k = need(d["words"])
            waits += k > n; one += n > 0; caught += n > 0 and k > n - 1  # last touch late: do we wait for it?
        print(f"{f:8} {name:36} waits for nothing {waits}/{len(D)}   would catch a late last touch {caught}/{one}")
