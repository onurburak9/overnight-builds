"""python late_real.py: late.py's calls on the ordinary clock, 12 at a time (they mostly wait). Writes late_real.json."""
import json, os; os.environ["REAL"] = "1"
from concurrent.futures import ProcessPoolExecutor
from late import FIND, SAYS, SPEAK, one
if __name__ == "__main__":
    jobs = [(v, *k, y) for v in (7, 8) for k in ((2.5, 0.5), (2.5, 1.5), (4.0, 1.5), (4.0, 2.5), (6.0, 3.5), (8.0, 2.5), (8.0, 3.5)) for y in SAYS[:1]]
    with ProcessPoolExecutor(14) as ex: out = list(ex.map(one, jobs))
    json.dump(out, open("late_real.json", "w"), indent=1)
    for o in out: print(o["version"], o["find_s"], o["speak"], "ok" if o["ok"] else "FAIL", "empty offer" if o["empty"] else "", "during" if o["during"] else "")
