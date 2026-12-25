"""Streaming tone detector: beeps and SIT tones, 20 ms frames, any sample rate.

Usage:
    det = ToneDetector(sr=16000)
    for frame in frames_of_20ms: events += det.push(frame)
Events are dicts: {"type": "beep_start"|"beep_end"|"sit", "t": seconds, ...}.
beep_start is emitted once the tone has lasted `min_dur` (so its t is the onset, reported late by min_dur).
"""
import numpy as np

DTMF_LOW = np.array([697, 770, 852, 941]); DTMF_HIGH = np.array([1209, 1336, 1477, 1633])
SIT = (913.8, 1370.6, 1776.7)

class ToneDetector:
    def __init__(self, sr=16000, frame_ms=20, fmin=350.0, fmax=2200.0, tonal_thr=0.85,
                 min_dur=0.12, max_jump_hz=25.0, harm_thr=0.012, min_piece=0.06, min_dur_strong=0.06, strong_q=0.93, min_level_db=-50.0, max_dur=1.6):
        self.sr, self.n = sr, int(sr * frame_ms / 1000)
        self.hop = frame_ms / 1000
        self.nfft = 1 << int(np.ceil(np.log2(2 * self.n * 2)))
        self.win = np.hanning(2 * self.n).astype(np.float32)
        self.freqs = np.fft.rfftfreq(self.nfft, 1 / sr)
        self.band = (self.freqs >= 300) & (self.freqs <= 3400)
        self.fmin, self.fmax = fmin, fmax
        self.tonal_thr, self.min_dur, self.max_jump = tonal_thr, min_dur, max_jump_hz
        self.min_level, self.max_dur = min_level_db, max_dur
        self.harm_thr = harm_thr
        self.min_piece = min_piece
        self.min_dur_strong, self.strong_q = min_dur_strong, strong_q
        self._train_t0 = 0.0
        self.prev = np.zeros(self.n, np.float32)
        self.i = 0
        self.run_q = []
        self.run = []          # frames of the current tonal run: (t, f1, f2)
        self.in_beep = False
        self.segments = []     # closed tonal segments (t0, t1, f) for SIT
        self.last_feat = None

    def _features(self, buf):
        spec = np.abs(np.fft.rfft(buf * self.win, self.nfft)) ** 2
        tot = spec[self.band].sum() + 1e-12
        level = 10 * np.log10(np.mean(buf ** 2) + 1e-12)
        s = spec.copy(); s[~self.band] = 0
        k1 = int(np.argmax(s)); f1 = self.freqs[k1]
        def bandsum(k): return spec[max(0, k - 3):k + 4].sum()
        e1 = bandsum(k1)
        s2 = s.copy(); s2[max(0, k1 - 6):k1 + 7] = 0
        k2 = int(np.argmax(s2)); e2 = bandsum(k2); f2 = self.freqs[k2]
        # harmonics of f1 also count (square-ish beeps), but only if f1 is in beep range
        eh = sum(bandsum(int(round(k1 * h))) for h in (3, 5) if k1 * h < len(spec) and self.band[int(round(k1 * h))])
        # energy at sub-harmonics (f1/2, f1/3) and the 2nd harmonic: speech and music have them, beeps don't
        sub = max(bandsum(int(round(k1 / d))) for d in (2, 3)) if k1 > 9 else 0.0
        h2 = bandsum(2 * k1) if 2 * k1 < len(spec) else 0.0
        self.last_harm = (sub / (e1 + 1e-12), h2 / (e1 + 1e-12))
        tonal1 = (e1 + eh) / tot
        tonal2 = (e1 + e2 + eh) / tot
        return level, f1, f2, tonal1, tonal2, e2 / (e1 + 1e-12)

    def _continues(self, f1, f2, r2):
        """v2: a frame continues the run if its peak matches the last frame's peak or second peak
        (dual tones flip between equal peaks), or the linear prediction of a sweep."""
        _, pf1, pf2 = self.run[-1]
        tol = self.max_jump
        if abs(f1 - pf1) <= tol or (r2 > 0.3 and abs(f1 - pf2) <= tol) or abs(f2 - pf1) <= tol and r2 > 0.3:
            return True
        if len(self.run) >= 3:
            a, b = self.run[-2][1], self.run[-1][1]
            if abs(b - a) < 120 and abs(f1 - (2 * b - a)) <= tol:
                return True
        return False

    def _is_dtmf(self, f1, f2, r2):
        if r2 < 0.2:
            return False
        lo, hi = sorted((f1, f2))
        return (np.min(np.abs(DTMF_LOW - lo)) < 25) and (np.min(np.abs(DTMF_HIGH - hi)) < 35)

    def _is_ringback(self, f1, f2, r2):
        lo, hi = sorted((f1, f2))
        if r2 > 0.2 and ((abs(lo - 440) < 20 and abs(hi - 480) < 20) or (abs(lo - 400) < 20 and abs(hi - 450) < 20)):
            return True
        # 440+480 is unresolved in a 20 ms frame: a single peak near 460 with strong beat
        return False

    def push(self, frame):
        frame = np.asarray(frame, np.float32)
        assert len(frame) == self.n, f"frame must be {self.n} samples"
        buf = np.concatenate([self.prev, frame]); self.prev = frame
        t = self.i * self.hop; self.i += 1
        level, f1, f2, tonal1, tonal2, r2 = self._features(buf)
        self.last_feat = (level, f1, f2, tonal1, tonal2, r2)
        ev = []
        tonal = level > self.min_level and (tonal1 > self.tonal_thr or (tonal2 > self.tonal_thr + 0.03 and r2 > 0.3))
        ok_f = self.fmin <= f1 <= self.fmax
        sub_r, h2_r = self.last_harm
        harmonic = sub_r > self.harm_thr or h2_r > self.harm_thr
        tonal = tonal and not harmonic
        bad = self._is_dtmf(f1, f2, r2) or self._is_ringback(f1, f2, r2)
        cont = bool(self.run) and self._continues(f1, f2, r2)
        if tonal and ok_f and not bad and (not self.run or cont):
            self.run.append((t, f1, f2)); self.run_q.append(max(tonal1, tonal2 if r2 > 0.3 else 0) - 10 * max(sub_r, h2_r))
        else:
            ev += self._close(t)
            if tonal and ok_f and not bad:
                self.run = [(t, f1, f2)]; self.run_q = [max(tonal1, tonal2 if r2 > 0.3 else 0) - 10 * max(sub_r, h2_r)]
        if self.run and not self.in_beep:
            dur = len(self.run) * self.hop
            # a train: earlier closed piece at the same frequency, ended < 120 ms before this run
            prior = self._train_prior(self.run[0][0], self.run[0][1])
            strong = dur >= self.min_dur_strong and float(np.min(self.run_q)) >= self.strong_q
            if strong or (dur + prior >= self.min_dur and (prior > 0 or dur >= self.min_dur)):
                t0 = self.run[0][0] - (self._train_t0 if prior > 0 else 0)
                self.in_beep = True
                ev.append({"type": "beep_start", "t": t0, "at": t + self.hop,
                           "freq": float(np.median([r[1] for r in self.run]))})
            elif False:
                self.in_beep = True
                ev.append({"type": "beep_start", "t": self.run[0][0], "at": t + self.hop,
                           "freq": float(np.median([r[1] for r in self.run]))})
        if self.in_beep and len(self.run) * self.hop > self.max_dur:
            # too long for a beep (ringback, held tone): retract
            ev.append({"type": "beep_cancel", "t": self.run[0][0], "at": t + self.hop})
            self.in_beep = False
            self.run = []
        return ev

    def _train_prior(self, t_start, f):
        """Total length of closed tonal pieces (>= min_piece) at frequency f (+-5%) chained with gaps < 120 ms
        ending right before t_start. Sets self._train_t0 to how far back the first piece starts."""
        tot, t_next, self._train_t0 = 0.0, t_start, 0.0
        for s0, s1, sf in reversed(self.segments):
            if t_next - s1 < 0.12 and abs(sf - f) / f < 0.05 and s1 - s0 >= self.min_piece:
                tot += s1 - s0; t_next = s0; self._train_t0 = t_start - s0
            else:
                break
        return tot

    def _close(self, t):
        ev = []
        if self.run:
            t0, t1 = self.run[0][0], self.run[-1][0] + self.hop
            f = float(np.median([r[1] for r in self.run]))
            self.segments.append((t0, t1, f)); self.segments = self.segments[-12:]
            if self.in_beep:
                ev.append({"type": "beep_end", "t": t1, "at": t + self.hop, "start": t0, "freq": f})
            ev += self._check_sit(t)
        self.run, self.in_beep = [], False
        return ev

    def _check_sit(self, t):
        """SIT = consecutive tones near 913.8 / 1370.6 / 1776.7 Hz. Segments broken up by packet loss are merged
        first (same frequency, gap < 100 ms). Two consecutive SIT tones (each 0.15-0.5 s, gap < 100 ms) are enough."""
        merged = []
        for s0, s1, f in self.segments:
            if merged and abs(merged[-1][2] - f) / f < 0.04 and s0 - merged[-1][1] < 0.1:
                merged[-1] = (merged[-1][0], s1, merged[-1][2])
            else:
                merged.append((s0, s1, f))
        def idx(f):
            for k, sf in enumerate(SIT):
                if abs(f - sf) / sf < 0.04:
                    return k
            return None
        for a, b in zip(merged, merged[1:]):
            ia, ib = idx(a[2]), idx(b[2])
            if ia is not None and ib == ia + 1 and b[0] - a[1] < 0.1 and \
               all(0.15 <= s[1] - s[0] <= 0.5 for s in (a, b)):
                self.segments = []
                return [{"type": "sit", "t": a[0], "at": t + self.hop}]
        return []

    def flush(self):
        return self._close(self.i * self.hop)

def detect(x, sr=16000, **kw):
    det = ToneDetector(sr=sr, **kw)
    ev = []
    for i in range(0, len(x) - det.n + 1, det.n):
        ev += det.push(x[i:i + det.n])
    ev += det.flush()
    # a beep_start followed by beep_cancel is dropped
    out = []
    for e in ev:
        if e["type"] == "beep_cancel":
            while out and out[-1]["type"] == "beep_start":
                out.pop()
            continue
        out.append(e)
    # drop beep_end whose start was cancelled
    starts = {round(e["t"], 3) for e in out if e["type"] == "beep_start"}
    return [e for e in out if e["type"] != "beep_end" or round(e["start"], 3) in starts]
