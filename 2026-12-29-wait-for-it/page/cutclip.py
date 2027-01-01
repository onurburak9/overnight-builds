"""The one phone number on the page that is heard twice: in pieces and whole. usage: cutclip.py WORK_DIR"""
import json, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import numpy as np, soundfile as sf
from evals.real_stt import audio
if __name__ == '__main__':
    t = next(t for t in json.load(open(sys.argv[1] + '/turns.json')) if f"{t['sid']}:{t['k']}" == '94fafe0f64b4492d:1'); y, sr = audio(sys.argv[1], t, t['segs'][0]['a'] - .3, t['segs'][-1]['b'] + .3); y = y / max(.01, np.abs(y).max()) * .85
    sf.write('page/clips/whole.mp3', y, sr, format='MP3'); print(round(len(y) / sr, 1), 's', [(round(s['a'] - t['segs'][0]['a'], 1), round(s['b'] - t['segs'][0]['a'], 1), ' '.join(s['w'])) for s in t['segs']])
