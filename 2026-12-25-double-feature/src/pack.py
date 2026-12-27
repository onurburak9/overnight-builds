"""data/screenings.json -> out/films.json: films once, screenings as short rows."""
import json, os, re, sys, unicodedata
SRC = sys.argv[1] if len(sys.argv) > 1 else 'data/sample.json'
R = json.load(open(SRC)); films, key, out = [], {}, []
load = lambda f: json.load(open(f)) if os.path.exists(f) else {}
REAL = SRC == 'data/screenings.json'
NOTES, HOME = (load('data/notes.json'), {t: h for h, ts in load('data/home.json').items() for t in ts}) if REAL else ({}, {})      # both optional
def tidy(n):                                                # notes to self -> words for a visitor
    if not n: return n
    n = re.sub(r'Program of two; runtime is the sum of the listed films \((\d+)\+(\d+)\); years [\d, ]+', r'Two films together, \1 and \2 min', n)
    n = n.replace('only the open-caption show is published for this date; other shows not yet listed', 'Other shows this day weren’t listed yet').replace('Program length approx. 118 min; feature is 85; shorts:', 'About 118 min with shorts:').replace('approx. ', 'about ').replace('page says live piano', 'live piano')
    return '; '.join(x.strip().rstrip('.') + ('.' if x.strip().endswith('Jr.') else '') for x in n.split(';')).rstrip('.')
TALK, talk = 25, lambda r: 'Q&A' in (r['note'] or '')     # a guess: cinemas list the film's length, not the talk's
def k(t): return re.sub('[^a-z0-9]+', '', unicodedata.normalize('NFD', t.lower()))
for r in sorted(R, key=lambda r: (r['date'], r['time'], r['cinema'])):
    assert r['runtime'] and 5 < r['runtime'] < 400 and re.fullmatch(r'\d\d:\d\d', r['time']), r
    f = (k(r['title']), r['cinema'])
    if f not in key:
        key[f] = len(films); films.append({x: r[x] for x in ('title', 'director', 'year', 'runtime', 'url')} | {'cinema': r['cinema'], 'about': NOTES.get(r['title'], {}).get('note'), 'genre': NOTES.get(r['title'], {}).get('genre'), 'home': HOME.get(r['title'])})
    out.append({'f': key[f], 'd': r['date'], 't': r['time'], 'fmt': r['format'], 'oc': r['oc'], 'x': r['soldOut'], 'note': tidy(r['note']) + (f'. {TALK} min added for the Q&A' if talk(r) else '') if r['note'] else None, 'talk': TALK if talk(r) else 0, 'src': r['source']})
seen = [(o['f'], o['d'], o['t']) for o in out]
dup = {s for s in seen if seen.count(s) > 1}
assert SRC != 'data/screenings.json' or set(HOME) <= {f['title'] for f in films}
print(len(films), 'films', len(out), 'screenings', 'duplicates:', dup)
json.dump({'films': films, 'shows': out} | ({'sample': True} if SRC != 'data/screenings.json' else {}), open('out/films.json', 'w'), ensure_ascii=False, separators=(',', ':'))
