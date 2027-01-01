import sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import glob, os, numpy as np, pytest, soundfile as sf
from evals.own_calls import report, read
D = os.path.expanduser('~/w')
@pytest.mark.skipif(not os.path.exists(D + '/hard/scenes.json'), reason='needs setup.sh and evals/hard.py')
@pytest.mark.parametrize('swap', [False, True])
def test_a_two_channel_call(tmp_path, swap):
    f = sorted(glob.glob(D + '/hard/*-show.npz'))[3]; z = np.load(f)['mix']; a, sr = sf.read(f"{D}/audio/agent/{os.path.basename(f)[:16]}.wav", dtype='int16'); a = np.repeat(a, 16000 // sr); a = np.concatenate([np.zeros(max(0, len(z) - len(a)), np.int16), a])[-len(z):]
    p = str(tmp_path / 'c.wav'); sf.write(p, np.stack([a, z] if swap else [z, a], 1), 16000); A, B = report(p, swap); assert len(A) == len(B) >= 2 and sum(x['silent'] for x in B) <= sum(x['silent'] for x in A)
def test_one_channel_is_refused(tmp_path):
    p = str(tmp_path / 'm.wav'); sf.write(p, np.zeros(16000, np.int16), 16000)
    with pytest.raises(SystemExit): read(p, False)
