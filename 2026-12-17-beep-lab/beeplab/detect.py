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
                 min_dur=0.12, max_jump_hz=25.0, harm_thr=0.012, min_piece=0.06, min_dur_strong=0.06, strong_q=0.93, min_level_db=-50.0, max_dur=1.6,
                 v3=True, latch=True, sweep_rel=0.07, sweep_q=0.93, train_piece2=0.04, v3_strong=True, v3_train=False, strong_qmax=1.0,
                 smear=True, smear_q=0.86, smear_adj=0.10, wide_bins=14, wide_q=0.95, wide_fmin=1000.0):
        self.sr, self.n = sr, int(sr * frame_ms / 1000)
        self.hop = frame_ms / 1000
        self.nfft = 1 << int(np.ceil(np.log2(2 * self.n * 2)))
        self.win = np.hanning(2 * self.n).astype(np.float32)
        self.freqs = np.fft.rfftfreq(self.nfft, 1 / sr)
        self.band = (self.freqs >= 300) & (self.freqs <= 3400)
        self.fmin, self.fmax = fmin, fmax
        self.tonal_thr, self.min_dur, self.max_jump = tonal_thr, min_dur, max_jump_hz
        self.min_level, self.max_dur = min_level_db, max_dur
        self.latch = latch; self.latch_f = None   # v3.4 (review M1): after a cancel, ignore the same tone until it stops
        self.harm_thr = harm_thr
        self.min_piece = min_piece
        self.min_dur_strong, self.strong_q = min_dur_strong, strong_q
        self._train_t0 = 0.0
        self.v3, self.sweep_rel, self.sweep_q, self.train_piece2 = v3, sweep_rel, sweep_q, train_piece2
        self.last_t2 = 0.0
        self.v3_strong, self.v3_train, self.strong_qmax = v3_strong, v3_train, strong_qmax
        self.smear, self.smear_q, self.smear_adj = smear, smear_q, smear_adj
        self.wide_bins, self.wide_q, self.wide_fmin = wide_bins, wide_q, wide_fmin
        self.last_wide = 0.0
        self.cur_smear = False
        self._train_n = 0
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
        self.last_wide = spec[max(0, k1 - self.wide_bins):k1 + self.wide_bins + 1].sum() / tot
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
        if self.cur_smear:
            # a smeared frame continues only a monotonic sweep (or starts one)
            step = f1 - pf1
            if abs(step) > self.sweep_rel * pf1 * 1.2 or abs(step) < 5:
                return False
            if len(self.run) >= 2 and (self.run[-1][1] - self.run[-2][1]) * step < 0:
                return False
            return True
        if self.v3 and abs(f1 - pf1) <= self.sweep_rel * pf1 and self.last_t2 >= self.sweep_q:
            # v3: a fast sweep smears over two bins; the top-two tonality stays high, so allow a 7% step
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
        self.last_feat = (level, f1, f2, tonal1, tonal2, r2); self.last_t2 = tonal2
        ev = []
        tonal = level > self.min_level and (tonal1 > self.tonal_thr or (tonal2 > self.tonal_thr + 0.03 and r2 > 0.3))
        ok_f = self.fmin <= f1 <= self.fmax
        sub_r, h2_r = self.last_harm
        harmonic = sub_r > self.harm_thr or h2_r > self.harm_thr
        # v3.1: a fast sweep spreads one tone over two neighbouring bins: single-peak tonality drops, the top-two stays high
        self.cur_smear = bool(self.v3 and self.smear and level > self.min_level and not tonal and
                              ((tonal2 >= self.smear_q and abs(f2 - f1) <= self.smear_adj * f1)
                               or (self.wide_q > 0 and f1 >= self.wide_fmin and self.last_wide >= self.wide_q)))
        # v3.3: fast high chirps smear over 3+ bins; the energy within +-14 bins (~110 Hz) of the peak stays >= 0.95
        tonal = (tonal or self.cur_smear) and not harmonic
        bad = self._is_dtmf(f1, f2, r2) or self._is_ringback(f1, f2, r2)
        if self.latch_f is not None:
            # v3.4: a tone cancelled as too long (ringback-like hold, fax CED) stays ignored until it stops or moves
            if tonal and ok_f and abs(f1 - self.latch_f) / self.latch_f < 0.05:
                return ev
            self.latch_f = None
        cont = bool(self.run) and self._continues(f1, f2, r2)
        if tonal and ok_f and not bad and (not self.run or cont):
            self.run.append((t, f1, f2)); self.run_q.append(max(tonal1, tonal2 if (r2 > 0.3 or self.cur_smear) else 0) - 10 * max(sub_r, h2_r))
        else:
            ev += self._close(t)
            if tonal and ok_f and not bad:
                self.run = [(t, f1, f2)]; self.run_q = [max(tonal1, tonal2 if r2 > 0.3 else 0) - 10 * max(sub_r, h2_r)]
        if self.run and not self.in_beep:
            dur = len(self.run) * self.hop
            # a train: earlier closed piece at the same frequency, ended < 120 ms before this run
            prior = self._train_prior(self.run[0][0], self.run[0][1])
            q = self.run_q[1:] if (self.v3 and self.v3_strong and len(self.run_q) >= 3) else self.run_q   # v3: the onset frame straddles silence
            strong = dur >= self.min_dur_strong and float(np.min(q)) >= self.strong_q
            if self.v3 and float(np.max(self.run_q)) > self.strong_qmax:
                strong = False   # v3: a score over 1 means overlapping bands were counted twice (close speech harmonics), never a clean tone
            piece_ok = dur >= (self.train_piece2 if self.v3 else self.hop)
            comp = self.hop * (1 + self._train_n) if (self.v3 and self.v3_train and prior > 0) else 0.0   # v3: the 40 ms window loses ~1 frame per piece
            if strong or (dur + prior + comp >= self.min_dur and ((prior > 0 and piece_ok) or dur >= self.min_dur)):
                t0 = self.run[0][0] - (self._train_t0 if prior > 0 else 0)
                self.in_beep = True; self.beep_t0 = t0
                ev.append({"type": "beep_start", "t": t0, "at": t + self.hop,
                           "freq": float(np.median([r[1] for r in self.run]))})
            elif False:
                self.in_beep = True
                ev.append({"type": "beep_start", "t": self.run[0][0], "at": t + self.hop,
                           "freq": float(np.median([r[1] for r in self.run]))})
        if self.in_beep and len(self.run) * self.hop > self.max_dur:
            # too long for a beep (ringback, held tone): retract
            ev.append({"type": "beep_cancel", "t": self.run[0][0], "at": t + self.hop})
            if self.latch:
                self.latch_f = float(np.median([r[1] for r in self.run[-5:]]))
            self.in_beep = False
            self.run = []
            if self.latch:
                self.run_q = []
        return ev

    def _train_prior(self, t_start, f):
        """Total length of closed tonal pieces (>= min_piece) at frequency f (+-5%) chained with gaps < 120 ms
        ending right before t_start. Sets self._train_t0 to how far back the first piece starts."""
        tot, t_next, self._train_t0 = 0.0, t_start, 0.0
        self._train_n = 0
        for s0, s1, sf in reversed(self.segments):
            if t_next - s1 < 0.12 and abs(sf - f) / f < 0.05 and s1 - s0 >= self.min_piece:
                tot += s1 - s0; t_next = s0; self._train_t0 = t_start - s0; self._train_n += 1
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
                # v3.2 fix: report the start that beep_start reported (a chained train starts at its first piece);
                # v2-v3.1 used this run's own start, so detect() dropped the end of every chained beep
                ev.append({"type": "beep_end", "t": t1, "at": t + self.hop,
                           "start": (self.beep_t0 if self.v3 else t0), "freq": f})
            ev += self._check_sit(t)
        self.run, self.in_beep = [], False
        if self.v3:
            self.run_q = []   # v3 fix: v2 kept stale quality values from earlier runs, blocking the short-beep path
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

def detect(x, sr=16000, raw=False, **kw):
    """raw=True returns the streaming events exactly as a live agent sees them (beep_start may later be
    followed by beep_cancel); the default drops cancelled starts after the fact (offline view)."""
    det = ToneDetector(sr=sr, **kw)
    ev = []
    for i in range(0, len(x) - det.n + 1, det.n):
        ev += det.push(x[i:i + det.n])
    ev += det.flush()
    if raw:
        return ev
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
