"""Speech probability for every 32 ms of every channel, from the voice detector bundled with LiveKit Agents.
usage: vad_all.py AUDIO_DIR OUT_DIR"""
import glob, os, sys
from multiprocessing import Pool
import numpy as np, soundfile as sf
from livekit import rtc
from livekit.local_inference import VAD, VAD_WINDOW_SAMPLES as W

def to16k(x, sr=8000):
    """Same resampler LiveKit uses for this step (QUICK)."""
    r = rtc.AudioResampler(sr, 16000, quality=rtc.AudioResamplerQuality.QUICK)
    fr = r.push(rtc.AudioFrame(x.tobytes(), sr, 1, len(x))) + r.flush()
    return np.concatenate([np.frombuffer(f.data, np.int16) for f in fr]) if fr else np.zeros(0, np.int16)

def one(a):
    f, out = a
    x, sr = sf.read(f, dtype='int16')
    y = to16k(x, sr); v = VAD(); n = len(y) // W
    p = np.array([v.predict(y[i*W:(i+1)*W]) for i in range(n)], np.float32)
    np.save(out, p); return len(y) / 16000 - len(x) / sr

if __name__ == '__main__':
    src, dst = sys.argv[1:3]; jobs = []
    for role in ('caller', 'agent'):
        os.makedirs(f'{dst}/{role}', exist_ok=True)
        for f in sorted(glob.glob(f'{src}/{role}/*.wav')):
            jobs.append((f, f'{dst}/{role}/{os.path.basename(f)[:-4]}.npy'))
    with Pool(4) as p: d = list(p.imap_unordered(one, jobs, 16))
    print(len(d), 'channels; resampler length error', min(d), max(d))
