"""Put the test numbers into the page. usage: fill.py final.json hard.json index.html"""
import json, re, sys
J = {**json.load(open(sys.argv[2])), **json.load(open(sys.argv[1]))}; R = {k: {n: v[n] for n in ('silent', 'kept')} for k, v in J.items() if '|' in k and isinstance(v, dict)}; p = sys.argv[3]; s = open(p).read()
s = re.sub(r'/\*RESULTS\*/.*?/\*END\*/', lambda m: '/*RESULTS*/' + json.dumps(R, separators=(',', ':')) + '/*END*/', s, flags=re.S); open(p, 'w').write(s); print(len(R), 'rows')
