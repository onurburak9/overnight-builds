"""data/sample.json: a made-up week in the same shape as the real listing, for the public repo.
Then: python3 src/pack.py data/sample.json"""
import itertools, json, os, random
R = random.Random(12); A = 'Paper Quiet Last Northern Glass Second Copper Slow Winter Hollow'.split(); B = 'Lantern Ferry Harvest Tenant Orchard Signal Garden Postman Tide Rehearsal'.split()
films = [{'title': f'The {A[i % 10]} {B[(i // 10 + i * 3) % 10]}', 'director': 'Sample Director', 'year': R.randrange(1930, 2027), 'runtime': R.randrange(75, 170), 'format': R.choice(['DCP', 'DCP', 'DCP', '35mm'])} for i in range(100)]
house = {'filmforum': (4, 720), 'quad': (4, 735), 'bam': (4, 780), 'moma': (1, 810), 'momi': (1, 765)}; out, once = [], itertools.cycle(films[30:])
for k in range(9):
    d = f'2026-12-{26 + k}' if k < 6 else f'2027-01-0{k - 5}'
    for n, (c, (screens, first)) in enumerate(house.items()):
        for s in range(screens):
            t, i = first + s * 10, n * 6 + s
            while t < 1300:
                f = next(once) if c in ('moma', 'momi') else films[i % 30]; out.append(f | {'cinema': c, 'date': d, 'time': f'{t // 60:02}:{t % 60:02}', 'soldOut': R.random() < .03, 'oc': R.random() < .08, 'note': 'Made-up sample', 'url': None, 'source': 'sample'})
                t += (f['runtime'] + 25 + 4) // 5 * 5; i += (3 if (t // 60) % 2 else 0)
os.makedirs('data', exist_ok=True); json.dump(out, open('data/sample.json', 'w'), ensure_ascii=False, indent=0); print(len(out), 'sample screenings')
