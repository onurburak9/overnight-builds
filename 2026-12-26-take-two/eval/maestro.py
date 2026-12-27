"""Two or three separate real performances of one piece (MAESTRO v3, piano, CC BY-NC-SA; for testing only, never published).
eval/maestro.py list            pieces played more than once
eval/maestro.py get OUT N       the first 100 s of N such pieces, up to 3 performances each, read out of the public zip by range requests"""
import sys, io, os, csv, zipfile, collections, urllib.request, json, subprocess
B = 'https://storage.googleapis.com/magentadata/datasets/maestro/v3.0.0/'
class Far(io.RawIOBase):
    def __init__(s, u): s.u = u; s.p = 0; s.n = int(urllib.request.urlopen(urllib.request.Request(u, method='HEAD')).headers['Content-Length'])
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.p
    def seek(s, o, w=0): s.p = o if w == 0 else s.p + o if w == 1 else s.n + o; return s.p
    def readinto(s, b):
        if s.p >= s.n: return 0
        d = urllib.request.urlopen(urllib.request.Request(s.u, headers={'Range': f'bytes={s.p}-{min(s.n, s.p + len(b)) - 1}'})).read(); b[:len(d)] = d; s.p += len(d); return len(d)
rows = list(csv.DictReader(io.StringIO(urllib.request.urlopen(B + 'maestro-v3.0.0.csv').read().decode()))); G = collections.defaultdict(list)
for r in rows: G[r['canonical_composer'].split()[-1] + ' ' + r['canonical_title']].append(r)
G = {k: v for k, v in G.items() if len(v) > 1 and max(float(r['duration']) for r in v) < 1.25 * min(float(r['duration']) for r in v)}
if sys.argv[1] == 'list': [print(len(v), k, [round(float(r['duration'])) for r in v]) for k, v in sorted(G.items(), key=lambda x: -len(x[1]))]; sys.exit()
def get(a):
    n, out = a; z = zipfile.ZipFile(io.BufferedReader(Far(B + 'maestro-v3.0.0.zip'), 1 << 22)); f = z.open('maestro-v3.0.0/' + n); d = f.read(100 * 192000 + 200)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'wav', '-i', '-', '-t', '100', '-ac', '1', '-ar', '11025', out], input=d)
    import mido; m = mido.MidiFile(file=io.BytesIO(z.read('maestro-v3.0.0/' + n.replace('.wav', '.midi')))); t = 0; o = []
    for x in m:
        t += x.time
        if x.type == 'note_on' and x.velocity and t < 99: o.append(round(t, 3))
    json.dump(o, open(out[:-4] + '.json', 'w')); return out
if __name__ == '__main__':
    from multiprocessing.pool import ThreadPool
    os.makedirs(sys.argv[2], exist_ok=True); K = sorted([k for k in G if k.split()[0] in ('Bach', 'Haydn', 'Scarlatti', 'Mozart', 'Schubert', 'Chopin')], key=lambda k: (k.split()[0] != 'Bach', -len(G[k])))[:int(sys.argv[3])]
    J = [(r['audio_filename'], f'{sys.argv[2]}/{i:02d}{j}.wav') for i, k in enumerate(K) for j, r in enumerate(G[k][:3])]; print(ThreadPool(6).map(get, J)[-1]); json.dump([dict(id=i, piece=k, n=len(G[k][:3])) for i, k in enumerate(K)], open(sys.argv[2] + '/index.json', 'w'))
