"""Free noise filters behind one interface: feed(int16 mono at .rate) -> int16, any chunk size, late but complete.
The total delay each one adds is measured by evals/plumbing.py, not taken from its paper."""
import os
import numpy as np
M = os.environ.get('MODELS', os.path.expanduser('~/m'))
class Filter:
    rate = 16000; hop = 160                       # samples in one step
    def __init__(self): self.q = np.zeros(0, np.int16)
    def feed(self, x):
        self.q = np.concatenate([self.q, x]); out = []
        while len(self.q) >= self.hop: out.append(self.step(self.q[:self.hop])); self.q = self.q[self.hop:]
        return np.concatenate(out) if out else np.zeros(0, np.int16)
class Off(Filter):
    def step(self, x): return x
class WebRTC(Filter):
    """LiveKit's own copy of WebRTC's processing; free, needs no cloud."""
    def __init__(self, ns=True, agc=False, rate=16000):
        super().__init__(); from livekit import rtc; self.rtc = rtc; self.rate = rate; self.hop = rate // 100
        self.a = rtc.AudioProcessingModule(noise_suppression=ns, auto_gain_control=agc, high_pass_filter=ns)
    def step(self, x):
        f = self.rtc.AudioFrame(data=bytearray(x.tobytes()), sample_rate=self.rate, num_channels=1, samples_per_channel=len(x)); self.a.process_stream(f)
        return np.frombuffer(f.data, np.int16).copy()
class RNN(Filter):
    """RNNoise works at 48 kHz, so 16 kHz audio goes up and comes back down."""
    rate = 48000; hop = 480
    def __init__(self):
        super().__init__(); from pyrnnoise.rnnoise import create, process_mono_frame; self.s = create(); self.f = process_mono_frame
    def step(self, x): return np.asarray(self.f(self.s, x)[0], np.int16).reshape(-1)
class Sherpa(Filter):
    def __init__(self, kind):
        super().__init__(); import sherpa_onnx as S
        m = S.OfflineSpeechDenoiserModelConfig(num_threads=1)
        if kind == 'gtcrn': m.gtcrn.model = f'{M}/gtcrn_simple.onnx'
        else: m.dpdfnet.model = f'{M}/{kind}.onnx'
        self.d = S.OnlineSpeechDenoiser(S.OnlineSpeechDenoiserConfig(model=m)); self.hop = self.d.frame_shift_in_samples; self.rate = self.d.sample_rate
    def step(self, x):
        y = np.asarray(self.d.run((x / 32768).astype(np.float32), self.rate).samples, np.float32); return (np.clip(y, -1, 1) * 32767).astype(np.int16)
class DTLN(Filter):
    def __init__(self):
        super().__init__(); import sys; sys.path.insert(0, os.environ.get('DTLN', os.path.expanduser('~/dtln'))); import importlib.util as u
        p = os.environ.get('DTLN', os.path.expanduser('~/dtln')) + '/livekit/plugins/dtln/noise_suppressor.py'; s = u.spec_from_file_location('dtln_ns', p); m = u.module_from_spec(s); s.loader.exec_module(m)
        from livekit import rtc; self.rtc = rtc; self.n = m.DTLNNoiseSuppressor(strength=1.0)
    def step(self, x): return np.frombuffer(self.n._process(self.rtc.AudioFrame(data=x.tobytes(), sample_rate=16000, num_channels=1, samples_per_channel=len(x))).data, np.int16).copy()
MAKE = {'off': Off, 'webrtc': WebRTC, 'rnnoise': RNN, 'dtln': DTLN, 'gtcrn': lambda: Sherpa('gtcrn'), 'dpdfnet2': lambda: Sherpa('dpdfnet2')}
