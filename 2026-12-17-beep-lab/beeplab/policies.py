"""When to start the voicemail message. Each policy returns the decision time (s); audio starts at
decision + tts (time to first audio). Recording starts at the beep's end, so audio before it is clipped.

- lk_silence: last speech end + 1.5 s (LiveKit AMD's machine_silence_threshold; transcript-only, can't hear the beep)
- fixed: last speech end + `delay` (a common hand-rolled rule)
- beep: detected beep end + 0.25 s hangover (pieces < 0.25 s apart chain into one beep); no beep by speech end + `fallback` s -> start then
- fused: beep if heard; if the greeting promises a tone ("tone", "beep") wait up to `promise_wait` s for it;
  otherwise like lk_silence
"""
import re
from . import detect

PROMISE = re.compile(r"\b(tone|beep)\b", re.I)

def speech_end(phrases):
    return phrases[-1]["t1"] if phrases else 0.0

def beep_end_events(ev, after, hang=0.25):
    """Beep ends after `after`, with pieces chained: a beep split by packet loss (or a train) ends only when no
    new tone starts within `hang` s. The returned event's "at" is when that is known (last end + hang)."""
    ends = sorted((e for e in ev if e["type"] == "beep_end" and e["start"] >= after - 0.3), key=lambda e: e["t"])
    out = []
    for e in ends:
        if out and e["start"] - out[-1]["t"] < hang:
            out[-1] = {**e, "start": out[-1]["start"]}
        else:
            out.append(dict(e))
    return [{**e, "at": max(e["at"], e["t"] + hang)} for e in out]

def lk_silence(phrases, ev, silence=1.5):
    return speech_end(phrases) + silence

def fixed(phrases, ev, delay=3.0):
    return speech_end(phrases) + delay

def beep(phrases, ev, fallback=3.5, pad=0.0):
    se = speech_end(phrases)
    # v2 (Dec 18): a beep that STARTED before the fallback is waited for, even if it ends after it
    b = [e for e in beep_end_events(ev, se) if e["start"] <= se + fallback]
    return b[0]["at"] + pad if b else se + fallback

def fused(phrases, ev, silence=1.5, promise_wait=4.0, pad=0.0):
    se = speech_end(phrases)
    text = " ".join(p["text"] for p in phrases)
    limit = se + (promise_wait if PROMISE.search(text) else silence)
    b = [e for e in beep_end_events(ev, se) if e["start"] <= limit]
    return b[0]["at"] + pad if b else limit

def beep_restart(phrases, ev, fallback=3.5, listen=10.0, pad=0.0):
    """Start at the beep, or at speech end + fallback; keep listening while the message plays and restart it after
    a beep that comes later (up to `listen` s after the fallback). The recording starts at the beep, so the restarted
    message is recorded whole. Assumes the beep detector hears the far end while the agent talks (echo-cancelled
    inbound audio, as on a SIP trunk); returns the time of the final (re)start."""
    se = speech_end(phrases)
    b = [e for e in beep_end_events(ev, se) if e["start"] <= se + fallback + listen]
    return b[0]["at"] + pad if b else se + fallback

def restarted(phrases, ev, fallback=3.5, listen=10.0):
    se = speech_end(phrases)
    b = [e for e in beep_end_events(ev, se) if e["start"] <= se + fallback + listen]
    return bool(b) and b[0]["start"] > se + fallback

POLICIES = {"lk_silence_1.5s": lk_silence, "fixed_3s": fixed, "beep_or_3.5s": beep, "fused": fused, "beep_restart_3.5s": beep_restart,
            "beep_restart_1.5s": lambda ph, ev: beep_restart(ph, ev, fallback=1.5)}
