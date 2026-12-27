"""A second, deliberately different router (label-setting over whole trips), used only to check router.py."""
import heapq, bisect
from collections import defaultdict

class Dij:
    def __init__(self, conns, links):
        trips = defaultdict(list)
        for c in conns: trips[c[4]].append(c)
        self.links = links; self.at = defaultdict(list)
        for t, cs in trips.items():
            cs.sort(key=lambda c: (c[0], c[1]))
            # keep trip order even when two hops share a time: chain a->b
            nxt = {c[2]: c for c in cs}; first = ({c[2] for c in cs} - {c[3] for c in cs})
            order = cs
            if len(first) == 1 and len(nxt) == len(cs):
                order, x = [], first.pop()
                while x in nxt: order.append(nxt[x]); x = nxt[x][3]
            for i, c in enumerate(order): self.at[c[2]].append((c[0], t, i, order))
        for v in self.at.values(): v.sort(key=lambda x: x[0])
        self.keys = {s: [x[0] for x in v] for s, v in self.at.items()}

    def run(self, access, start, until):
        q = [(start + w, s) for s, w in access.items()]; heapq.heapify(q)
        done, alight = set(), {}
        while q:
            t, s = heapq.heappop(q)
            if s in done: continue
            done.add(s)
            ks = self.keys.get(s, []); seen = self.at.get(s, [])
            for j in range(bisect.bisect_left(ks, t), len(ks)):
                if ks[j] > until: break
                _, _, i, order = seen[j]
                for c in order[i:]:
                    if c[0] > until: break
                    if c[1] < alight.get(c[3], 10 ** 9):
                        alight[c[3]] = c[1]
                        for n, w in self.links[c[3]]:
                            if n not in done: heapq.heappush(q, (c[1] + w, n))
        return alight
