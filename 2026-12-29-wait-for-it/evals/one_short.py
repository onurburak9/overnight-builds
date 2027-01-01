"""When what the recogniser wrote is one digit short of a whole number, what had happened? Every address and phone answer, scored against what a person typed.
usage: one_short.py WORK_DIR STT_DIR"""
import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.real_words import *
from evals.digits import digits, lost
from waitfor.enough import one_short
if __name__ == '__main__':
    T, _ = load(sys.argv[1]); T = [t for t in T if t['kind'] in KINDS]; print(f'{len(T)} answers')
    for f in sorted(glob.glob(sys.argv[2] + '/*.json')):
        n = os.path.basename(f)[:-5]; g = stt(n, json.load(open(f))); hit = []; whole = []
        for t in T:
            x, h, k = (g(t) or [(0, '')])[-1][1], typed(t)[-1][1], which(t); full = E.state(k, h) == 'complete'
            if full and E.state(k, x) != 'complete': whole.append(one_short(k, x))
            if one_short(k, x): hit.append(lost(digits(h), digits(x)) if full else 'really said one short' if one_short(k, h) else 'not a whole US number as typed either')
        c = {k: hit.count(k) for k in sorted(set(hit), key=hit.count, reverse=True)}
        print(f'{n:14s} one short in {len(hit)} answers: a lost double in {100*c.get("one of a pair", 0)/max(1, len(hit)):.0f}%   {c}\n{"":14s} of the {len(whole)} whole numbers it did not write whole, {100*np.mean(whole):.0f}% are caught')
