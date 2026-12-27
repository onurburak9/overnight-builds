"""Subway router for one service date: earliest arrival between cinemas, from the MTA's GTFS feed.

Connection scan over that date's trips. Times are seconds after midnight of the service date and may
pass 24h; trips of the previous service date that run past midnight are included for early hours.
"""
import csv, math, datetime as dt
from collections import defaultdict

WALK = 80 / 60          # metres per second (80 m a minute)
DETOUR = 1.3            # street distance over straight-line distance
ACCESS_MAX = 1400       # metres (street) from a cinema to a station
STATION = 60            # seconds between the street and a platform, each way
PAD = 90                # extra seconds on every change, so a route with fewer changes wins a near tie
SAME = 120              # default change within a station if the feed gives none

CINEMAS = {
    'filmforum': ('Film Forum', 40.72813, -74.00418),
    'quad': ('Quad Cinema', 40.73611, -73.99597),
    'bam': ('BAM Rose Cinemas', 40.68641, -73.97765),
    'moma': ('MoMA', 40.76110, -73.97745),
    'momi': ('Museum of the Moving Image', 40.75632, -73.92393),
    'metrograph': ('Metrograph', 40.71500, -73.99112),
    'flc': ('Film at Lincoln Center', 40.77390, -73.98400),
    'ifc': ('IFC Center', 40.73128, -74.00156),
    'roxy': ('Roxy Cinema', 40.71945, -74.00500),
    'paris': ('Paris Theater', 40.76370, -73.97430),
}

def metres(a, b, c, d):
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2))
    return 6371000 * math.hypot(math.radians(c - a), x) * DETOUR

def sec(s):
    h, m, x = s.split(':'); return int(h) * 3600 + int(m) * 60 + int(x)

def rows(folder, name):
    with open(f'{folder}/{name}.txt', newline='', encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)

class Feed:
    def __init__(self, folder):
        self.name, self.pos, self.parent = {}, {}, {}
        for r in rows(folder, 'stops'):
            self.parent[r['stop_id']] = r['parent_station'] or r['stop_id']
            if not r['parent_station']:
                self.name[r['stop_id']] = r['stop_name']
                self.pos[r['stop_id']] = (float(r['stop_lat']), float(r['stop_lon']))
        self.moves = defaultdict(dict)
        for r in rows(folder, 'transfers'):
            self.moves[r['from_stop_id']][r['to_stop_id']] = int(r['min_transfer_time'] or 0)
        self.route = {r['route_id']: r['route_short_name'] for r in rows(folder, 'routes')}
        self.cal = list(rows(folder, 'calendar'))
        self.exc = defaultdict(dict)
        for r in rows(folder, 'calendar_dates'):
            self.exc[r['date']][r['service_id']] = r['exception_type']
        self.trips = {r['trip_id']: (r['service_id'], self.route[r['route_id']], r['trip_headsign']) for r in rows(folder, 'trips')}
        by = defaultdict(list)
        for r in rows(folder, 'stop_times'):
            by[r['trip_id']].append((int(r['stop_sequence']), self.parent[r['stop_id']], sec(r['arrival_time']), sec(r['departure_time'])))
        self.service = defaultdict(list)          # service -> [(trip, stops in order)]
        for t, v in by.items():
            v.sort(); self.service[self.trips[t][0]].append((t, v))

    def services(self, day):
        ymd = day.strftime('%Y%m%d'); wd = day.strftime('%A').lower()
        on = {r['service_id'] for r in self.cal if r[wd] == '1' and r['start_date'] <= ymd <= r['end_date']}
        for s, k in self.exc[ymd].items():
            on.add(s) if k == '1' else on.discard(s)
        return on

    def day(self, day):
        """Connections (dep, arr, from, to, trip) running on this date, sorted by departure."""
        out = []
        for d, shift in ((day - dt.timedelta(1), -86400), (day, 0), (day + dt.timedelta(1), 86400)):
            for s in self.services(d):
                for t, v in self.service[s]:
                    if shift < 0 and v[-1][2] + shift < 0: continue
                    if shift > 0 and v[0][3] > 4 * 3600: continue
                    for a, b in zip(v, v[1:]):
                        out.append((a[3] + shift, b[2] + shift, a[1], b[1], (t, shift)))
        out.sort(key=lambda c: (c[0], c[1]))
        return out

    def access(self, lat, lon, limit=ACCESS_MAX):
        """Stations on foot from a point: {station: seconds to the platform}."""
        out = {}
        for s, (a, b) in self.pos.items():
            m = metres(lat, lon, a, b)
            if m <= limit: out[s] = round(m / WALK) + STATION
        return out

    def links(self):
        """Change times: {station: [(other station, seconds)]}, the same station included."""
        out = {}
        for s in self.name:
            d = dict(self.moves.get(s, {})); d.setdefault(s, SAME)
            d[s] = max(d[s], 60)                 # even a cross-platform change takes a moment
            out[s] = [(c, w + PAD) for c, w in d.items()]
        return out

def scan(conns, links, access, start, until, index=None):
    """Earliest arrival from a start time. Returns {station: (seconds, back pointer)} for alighting."""
    ready = {s: start + w for s, w in access.items()}   # earliest you can board at a station
    came = {s: None for s in ready}                     # how you got ready there
    aboard, alight = {}, {}
    import bisect
    i = bisect.bisect_left(index, start) if index else 0
    inf = 10 ** 9
    for k in range(i, len(conns)):
        dep, arr, a, b, trip = conns[k]
        if dep > until: break
        if trip not in aboard:
            if ready.get(a, inf) > dep: continue
            aboard[trip] = (a, dep, came[a])
        if arr < alight.get(b, (inf,))[0]:
            leg = (aboard[trip][0], aboard[trip][1], b, arr, trip, aboard[trip][2])
            alight[b] = (arr, leg)
            for c, w in links[b]:
                if arr + w < ready.get(c, inf):
                    ready[c] = arr + w; came[c] = leg
    return alight

def legs(leg):
    out = []
    while leg: out.append(leg[:5]); leg = leg[5]
    return out[::-1]
