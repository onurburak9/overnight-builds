"""How often did callers have to say something again? One line for each room and setup of talk.py's files. usage: again.py OUT_DIR SPLIT"""
import collections, glob, json, re, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
from evals.talk import judge
G = collections.defaultdict(list)
for f in sorted(glob.glob(f'{sys.argv[1]}/U-{sys.argv[2]}-*.json')): k, a = re.match(r'U-\w+?-(\w+)-\d+-(.*)\.json', f.rsplit('/', 1)[1]).groups(); G[k, a] += [judge(r) for r in json.load(open(f)).values()]
for (k, a), J in sorted(G.items()): s = lambda x: sum(j[x] for j in J); w = max(1, s('words')); print(f"{k:7}{a:32}{len(J)} calls | {s('done')} of {s('turns')} answered, said again {s('again')} | nobody asked {s('extra')}, begun too early {s('early')} | words of 100: room +{100 * s('room') / w:.0f}, lost {100 * s('lost') / w:.0f} | calls finished {s('all')}")
