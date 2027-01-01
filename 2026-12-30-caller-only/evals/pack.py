"""Keep what the voice detector heard (hours of filter time) in one small file. usage: pack.py pack|unpack HEAR_DIR FILE.gz [FILTER ...]"""
import gzip, json, os, sys, numpy as np
how, d, f = sys.argv[1:4]
if how == 'pack':
    K = [(n, i[:-4], np.round(np.load(f'{d}/{n}/{i}') * 255).astype(np.uint8)) for n in (sys.argv[4:] or sorted(os.listdir(d))) for i in sorted(os.listdir(f'{d}/{n}'))]
    with gzip.open(f, 'wb', 9) as g: g.write((json.dumps([(n, i, len(x)) for n, i, x in K]) + '\n').encode()); g.write(b''.join(x.tobytes() for *_, x in K))
else:
    with gzip.open(f) as g: H = json.loads(g.readline()); y = np.frombuffer(g.read(), np.uint8)
    k = 0
    for n, i, m in H:
        os.makedirs(f'{d}/{n}', exist_ok=True); p = f'{d}/{n}/{i}.npy'; os.path.exists(p) or np.save(p, y[k:k + m].astype(np.float32) / 255); k += m
    print(len(H), 'scenes put back')
