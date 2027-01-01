"""Print conversations of talk.py as a list of moments. usage: line.py OUT.json [N]"""
import json, sys
for i, r in list(json.load(open(sys.argv[1])).items())[:int(sys.argv[2]) if len(sys.argv) > 2 else 99]:
    e = [(a, f'   caller {a:.1f}-{b:.1f}') for a, b in r['spoke']] + [(a, f'      agent heard {a:.1f}-{b:.1f} (at {n:.1f} s of its reply)') for a, b, n, *_ in r['on']] + [(t, f'  turn {t:.1f} "{x}"') for t, x in r['asked']]
    print(i, 'down', r['down'], 'dropped', r['dropped']); print('\n'.join(x for _, x in sorted(e)))
