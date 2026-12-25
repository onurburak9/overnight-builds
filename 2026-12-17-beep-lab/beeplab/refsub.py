"""Reference-aware echo suppression in front of the (unchanged, frozen) tone detector. 1:17 run, Dec 18.

The agent knows what it is saying. Given its outgoing audio `ref` (aligned to the inbound timeline at the moment the
agent started speaking), estimate the echo delay by cross-correlation (0-300 ms), then do spectral subtraction per
40 ms STFT frame: the echo gain per frame is the median of |Y|^2/|R|^2 over the bins where the reference is strong
(a beep sits in a few bins, so the median ignores it), and |S|^2 = max(|Y|^2 - over * g * |R|^2, floor * |Y|^2).
The cleaned audio is resynthesised (sqrt-Hann, 50% overlap) and fed to detect.detect as usual.
Offline here (whole call at once); a streaming version would keep a running delay estimate and work frame by frame."""
import numpy as np

def estimate_delay(y, ref, sr, start, max_delay=0.3, span=2.0):
    a = int(start * sr); n = int(span * sr); m = int(max_delay * sr)
    r = ref[a:a + n]
    if len(r) < n // 2 or not np.any(r): return 0
    best, bd = -1.0, 0
    seg = y[a:a + n + m]
    for d in range(0, m + 1, int(0.0025 * sr)):           # 2.5 ms steps
        s = seg[d:d + len(r)]
        if len(s) < len(r): break
        c = abs(float(np.dot(s, r))) / (np.linalg.norm(s) * np.linalg.norm(r) + 1e-9)
        if c > best: best, bd = c, d
    return bd

def suppress(y, ref, sr=16000, start=0.0, over=2.0, floor=0.05, top=0.3, win_s=0.04):
    d = estimate_delay(y, ref, sr, start)
    r = np.zeros_like(y); r[d:] = ref[:len(y) - d]
    n = int(win_s * sr); hop = n // 2; w = np.sqrt(np.hanning(n + 1)[:-1]).astype(np.float32)
    out = np.zeros(len(y) + 3 * n, np.float32); yp = np.concatenate([np.zeros(hop, np.float32), y, np.zeros(n, np.float32)])
    rp = np.concatenate([np.zeros(hop, np.float32), r, np.zeros(n, np.float32)])
    for i in range(0, len(y) + hop + 1, hop):
        Y = np.fft.rfft(yp[i:i + n] * w); R = np.fft.rfft(rp[i:i + n] * w)
        P, Q = np.abs(Y) ** 2, np.abs(R) ** 2
        if Q.sum() < 1e-10:
            S = Y
        else:
            k = Q >= np.quantile(Q, 1 - top)
            g = float(np.median(P[k] / (Q[k] + 1e-12)))
            M = np.maximum(P - over * g * Q, floor * P)
            S = Y * np.sqrt(M / (P + 1e-12))
        out[i:i + n] += (np.fft.irfft(S, n) * w).astype(np.float32)
    out = out[hop:hop + len(y)]
    return out, d / sr


class StreamingRefSub:
    """Frame-by-frame version (1:17 run): push 20 ms of inbound audio and the 20 ms the agent played at the same time;
    get 20 ms of cleaned audio back, 20 ms late (40 ms sqrt-Hann windows, 50% overlap). The echo delay is re-estimated
    from the audio heard so far (causal): every 0.1 s during the agent's first second, then every 0.25 s."""
    def __init__(self, sr=16000, over=2.0, floor=0.05, top=0.3, max_delay=0.3, frame_ms=20, win_ms=40):
        """win_ms (2:17 run): analysis window. 40 ms = the frozen default (hop = one 20 ms frame, 20 ms latency).
        A longer window (e.g. 128 ms) processes blocks of win_ms/2 and returns 20 ms frames win_ms/2 late."""
        self.sr, self.over, self.floor, self.top, self.max_delay = sr, over, floor, top, max_delay
        self.frame = int(sr * frame_ms / 1000)
        self.hop = int(sr * win_ms / 2000); self.n = 2 * self.hop
        # samples between a frame going in and its cleaned copy coming out. Block mode keeps one block of zeros queued so
        # a 20 ms pop never finds the queue short (blocks of win/2 arrive unevenly in 20 ms steps): latency = 2 blocks.
        self.latency = self.hop if self.hop == self.frame else 2 * self.hop
        self._pm = []; self._pr = []; self._q = np.zeros(0 if self.hop == self.frame else self.hop, np.float32)
        self.w = np.sqrt(np.hanning(self.n + 1)[:-1]).astype(np.float32)
        self.M = np.zeros(sr * 4, np.float32); self.Rf = np.zeros(sr * 4, np.float32); self.len = 0
        self.t_ref0 = None; self.delay = 0; self.next_est = None
        self.tail = np.zeros(self.hop, np.float32); self.prev_mic = np.zeros(self.hop, np.float32)

    def _causal_delay(self, step_s=0.0025, max_span=2.0):
        """Delay (samples) that best aligns the reference with the inbound audio heard so far: for each candidate d,
        correlate ref[t0 : end-d] with mic[t0+d : end] (only what has already arrived)."""
        t0 = self.t_ref0; end = self.len; sr = self.sr
        lo = max(t0, end - int(max_span * sr))
        best, bd = -1.0, self.delay
        for d in range(0, int(self.max_delay * sr) + 1, int(step_s * sr)):
            r = self.Rf[lo:end - d]; m = self.M[lo + d:end]
            if len(r) < int(0.08 * sr): break
            c = abs(float(np.dot(m, r))) / (np.linalg.norm(m) * np.linalg.norm(r) + 1e-9)
            if c > best: best, bd = c, d
        return bd

    def push(self, mic, ref):
        """Push one 20 ms frame of inbound audio and of the agent's outgoing audio; get one 20 ms frame back."""
        mic = np.asarray(mic, np.float32); ref = np.asarray(ref, np.float32)
        if self.hop == self.frame:
            return self._block(mic, ref)
        self._pm.append(mic); self._pr.append(ref)
        if sum(len(x) for x in self._pm) >= self.hop:
            m = np.concatenate(self._pm); r = np.concatenate(self._pr)
            self._q = np.concatenate([self._q, self._block(m[:self.hop], r[:self.hop])])
            self._pm = [m[self.hop:]] if len(m) > self.hop else []; self._pr = [r[self.hop:]] if len(r) > self.hop else []
        out, self._q = self._q[:len(mic)], self._q[len(mic):]
        assert len(out) == len(mic), "streaming refsub queue ran short"
        return out

    def _block(self, mic, ref):
        i = self.len
        if i + self.hop > len(self.M):
            self.M = np.concatenate([self.M, np.zeros_like(self.M)]); self.Rf = np.concatenate([self.Rf, np.zeros_like(self.Rf)])
        self.M[i:i + self.hop] = mic; self.Rf[i:i + self.hop] = ref; self.len += self.hop
        if self.t_ref0 is None and np.any(ref): self.t_ref0 = i; self.next_est = i + int(0.1 * self.sr)
        if self.next_est is not None and i >= self.next_est:
            self.delay = self._causal_delay()
            early = self.len - self.t_ref0 < self.sr          # first second of agent speech: re-estimate every 0.1 s
            self.next_est = i + int((0.1 if early else 0.25) * self.sr)
        buf = np.concatenate([self.prev_mic, mic]); self.prev_mic = mic
        # reference samples that line up with this window: ref played `delay` samples earlier
        a = i - self.hop - self.delay
        rr = np.zeros(self.n, np.float32)
        if a + self.n > 0 and self.t_ref0 is not None:
            lo = max(0, a); seg = self.Rf[lo:min(a + self.n, self.len)]; rr[lo - a:lo - a + len(seg)] = seg
        Y = np.fft.rfft(buf * self.w); R = np.fft.rfft(rr * self.w)
        P, Q = np.abs(Y) ** 2, np.abs(R) ** 2
        if Q.sum() >= 1e-10:
            k = Q >= np.quantile(Q, 1 - self.top)
            g = float(np.median(P[k] / (Q[k] + 1e-12)))
            Y = Y * np.sqrt(np.maximum(P - self.over * g * Q, self.floor * P) / (P + 1e-12))
        s = (np.fft.irfft(Y, self.n) * self.w).astype(np.float32)
        out = self.tail + s[:self.hop]; self.tail = s[self.hop:].copy()
        return out

def suppress_streaming(y, ref, sr=16000, **kw):
    """Run StreamingRefSub over a whole call; returns audio aligned with the input (the 20 ms latency removed)."""
    st = StreamingRefSub(sr, **kw); h = st.frame
    lat = st.latency
    y = np.concatenate([y, np.zeros(lat + st.hop, np.float32)]); ref = np.concatenate([ref, np.zeros(lat + st.hop, np.float32)])
    out = [st.push(y[i:i + h], ref[i:i + h]) for i in range(0, len(y) - h + 1, h)]
    o = np.concatenate(out); n = len(y) - lat - st.hop
    return o[lat:lat + n] if len(o) >= lat + n else np.pad(o[lat:], (0, lat + n - len(o)))
