"""Two-channel files made from noise bursts in the shape of speech won't fool a voice detector, so these use real calls when the
data is there (sh setup.sh), and otherwise only the error paths."""
import json, os, sys, pytest; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, soundfile as sf
from evals import own_calls
W = os.environ.get('WORK', '/tmp/w')
def test_mono_and_broken_files_are_skipped_not_fatal(tmp_path, capsys):
    sf.write(tmp_path / 'mono.wav', np.zeros(8000, np.int16), 8000); (tmp_path / 'bad.wav').write_bytes(b'nope'); assert own_calls.main([str(tmp_path)]) is None
    o = capsys.readouterr().out; assert 'needs 2' in o and o.count('skipped') == 2 and '--caller 1' in o
def test_silence_has_no_turns(tmp_path): sf.write(tmp_path / 'a.wav', np.zeros((16000, 2), np.int16), 8000); assert own_calls.main([str(tmp_path)]) is None
@pytest.mark.skipif(not os.path.isdir(f'{W}/audio'), reason='recordings not downloaded')
def test_real_calls_give_the_same_turns_as_the_dataset_run(tmp_path, capsys):
    from evals.make_turns import call
    T = json.load(open(f'{W}/turns.json')); ids = [t['sid'] for t in T if t['kind'] == 'address'][:3]
    for sid in ids:
        s, sh, *_ = call(W, sid); y = {}
        for r in ('caller', 'agent'): x, sr = sf.read(f'{W}/audio/{r}/{sid}.wav', dtype='int16'); y[r] = np.concatenate([np.zeros(round(sh[r] * sr), np.int16), x])
        n = max(map(len, y.values())); sf.write(tmp_path / f'{sid}.wav', np.stack([np.pad(y[r], (0, n - len(y[r]))) for r in ('caller', 'agent')], 1), 8000)
        json.dump([dict(a=u['a'], b=u['b'], text=' '.join(u['w'])) for u in s['agent'] if u['w']] + [dict(a=g['a'], b=g['b'], who='caller', text=' '.join(g['w'])) for g in s['caller'] if g['w']], open(tmp_path / f'{sid}.json', 'w'))
    out = own_calls.main([str(tmp_path), '--json', str(tmp_path / 'o.json')]); want = sum(t['sid'] in ids for t in T)
    assert abs(out['turns'] - want) <= 2 and 'address' in out['by'] and json.load(open(tmp_path / 'o.json'))['turns'] == out['turns']
    assert 'Only' in capsys.readouterr().out
@pytest.mark.skipif(not os.path.isdir(f'{W}/audio'), reason='recordings not downloaded')
def test_the_callers_words_end_the_longer_wait(tmp_path):
    from evals.make_turns import call
    T = json.load(open(f'{W}/turns.json')); t = next(t for t in T if t['kind'] == 'address' and t['shift'] == 0 and len(t['segs']) < 6); s, sh, *_ = call(W, t['sid'])
    x = [sf.read(f"{W}/audio/{r}/{t['sid']}.wav", dtype='int16')[0] for r in ('caller', 'agent')]; x[1] = np.concatenate([np.zeros(round(sh['agent'] * 8000), np.int16), x[1]]); n = min(map(len, x)); sf.write(tmp_path / 'a.wav', np.stack([v[:n] for v in x], 1), 8000)
    said = [dict(a=u['a'], b=u['b'], text=' '.join(u['w'])) for u in s['agent'] if u['w']]; g = [v for v in t['segs'] if v['w']]
    theirs = [dict(a=v['a'], b=v['b'], who='caller', text='733 First Street' if v is g[0] and len(g) > 1 else 'Portland Oregon 97201' if len(g) > 1 else '733 First Street Portland Oregon 97201') for v in g]
    json.dump(said + theirs, open(tmp_path / 'a.json', 'w')); ts = [u for u in own_calls.turns_of(str(tmp_path / 'a.wav'), 0) if u['kind'] == 'address' and abs(u['segs'][0]['a'] - g[0]['a']) < .5]
    assert ts and ts[0]['state'][-1] == 'complete' and (len(g) == 1 or ts[0]['state'][0] == 'hold')
