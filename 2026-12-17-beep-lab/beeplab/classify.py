"""Call classifiers. Each returns {"label": human|machine-vm|unavailable|notsure, "t": decision time (s), "why": str}.

- asterisk(): port of Asterisk app_amd's state logic with its default parameters (app_amd.c dflt* values).
  Frame silence = mean |sample| * 32768 below silenceThreshold (256), as ast_dsp_silence does on 16-bit audio.
  `adaptive=True` swaps the fixed threshold for noise floor + 9 dB (our variant, not Asterisk's).
- transcript(): rules over the script's phrases, each known at phrase end + endpoint + STT delay. Stand-in for
  LiveKit AMD v2's LLM classifier (which also works on transcripts only); labelled as a stand-in everywhere.
- tones(): SIT -> unavailable, beep -> machine-vm, from the streaming ToneDetector.
- fused(): tones first (they are near-certain and early), then transcript, then timing.
"""
import re
import numpy as np
from . import detect

ASTERISK = dict(initialSilence=2500, greeting=1500, afterGreetingSilence=800, totalAnalysisTime=5000,
                minimumWordLength=100, betweenWordsSilence=50, maximumNumberOfWords=2, silenceThreshold=256,
                maximumWordLength=5000)

def asterisk(x, sr, adaptive=False, **over):
    p = {**ASTERISK, **over}
    n = int(sr * 0.02)
    mag = np.array([np.mean(np.abs(x[i:i + n])) * 32768 for i in range(0, len(x) - n + 1, n)])
    if adaptive:
        floor = np.percentile(mag[: max(5, int(len(mag) * 0.5))], 10)
        thr = floor * 10 ** (9 / 20)
    else:
        thr = p["silenceThreshold"]
    sil_run = voice_run = 0.0; words = 0; in_word = False; heard_voice = False; greeting = 0.0
    for i, m in enumerate(mag):
        t = (i + 1) * 0.02; ms = 20.0
        if t * 1000 >= p["totalAnalysisTime"]:
            return {"label": "notsure", "t": t, "why": "TOOLONG"}
        if m < thr:                                   # silence frame
            sil_run += ms; voice_run = 0.0
            if in_word and sil_run >= p["betweenWordsSilence"]:
                in_word = False
            if not heard_voice and sil_run >= p["initialSilence"]:
                return {"label": "machine-vm", "t": t, "why": "INITIALSILENCE"}
            if heard_voice and sil_run >= p["afterGreetingSilence"]:
                return {"label": "human", "t": t, "why": "HUMAN"}
        else:                                         # voice frame
            voice_run += ms
            if heard_voice:
                greeting += ms
            if voice_run >= p["minimumWordLength"] and not in_word:
                in_word = True; words += 1; heard_voice = True; sil_run = 0.0
                if words >= p["maximumNumberOfWords"] + 1:
                    return {"label": "machine-vm", "t": t, "why": "MAXWORDS"}
            if voice_run >= p["maximumWordLength"]:
                return {"label": "machine-vm", "t": t, "why": "MAXWORDLENGTH"}
            if greeting >= p["greeting"]:
                return {"label": "machine-vm", "t": t, "why": "LONGGREETING"}
            if in_word:
                sil_run = 0.0
    return {"label": "notsure", "t": len(x) / sr, "why": "END"}

# Keyword rules. Every alternative must appear in a DEV script (tests/test_no_leak.py checks this). v1 (Dec 17)
# also held four phrases that appear only in held-out scripts ("away at the moment", "nobody is available",
# "no longer in service", "circuits are busy"): an outside review (Dec 18, 3:17 run) caught that leak; they are
# kept below as VM_V1 / UNAV_V1 for the record only.
VM_ALTS = [r"leave (me )?(a|your) (message|voicemail|name)", r"record your message", r"at the (tone|beep)",
           r"after the (tone|beep)", r"voice ?mail", r"not available", r"can't take your call", r"missed you",
           r"voice message system", r"reached"]
UNAV_ALTS = [r"not in service", r"cannot be completed", r"disconnected", r"mailbox is full"]
VM = re.compile("|".join(VM_ALTS), re.I)
UNAV = re.compile("|".join(UNAV_ALTS), re.I)
VM_V1 = re.compile("|".join(VM_ALTS + [r"away at the moment", r"nobody is available"]), re.I)
UNAV_V1 = re.compile("|".join(UNAV_ALTS + [r"no longer in service", r"circuits are busy"]), re.I)
HUMAN_HINT = re.compile(r"\b(hello|hi|yes|yeah|speaking|who('s| is) this|good (morning|afternoon))\b", re.I)

def transcript(phrases, endpoint=0.5, stt_delay=0.3, max_human_words=6):
    """Turn = phrases separated by < endpoint s. Each turn is classified at its end + endpoint + stt_delay."""
    turns, cur = [], []
    for p in phrases:
        if cur and p["t0"] - cur[-1]["t1"] >= endpoint:
            turns.append(cur); cur = []
        cur.append(p)
    if cur:
        turns.append(cur)
    text = ""; uncertain = 0
    for tu in turns:
        text = (text + " " + " ".join(p["text"] for p in tu)).strip()
        t = tu[-1]["t1"] + endpoint + stt_delay
        if UNAV.search(text):
            return {"label": "unavailable", "t": t, "why": "keywords"}
        if VM.search(text):
            return {"label": "machine-vm", "t": t, "why": "keywords"}
        words = len(text.split())
        if words <= max_human_words and HUMAN_HINT.search(text) or words <= 3:
            return {"label": "human", "t": t, "why": "short greeting"}
        uncertain += 1
        if uncertain >= 3:
            return {"label": "notsure", "t": t, "why": "max_uncertain_turns"}
    return {"label": "notsure", "t": (turns[-1][-1]["t1"] if turns else 0) + 10.0, "why": "idle_timeout"}

def _vm_beeps(ev):
    """Beep starts that are not part of a SIT. A beep near the first SIT tone (914 Hz) only counts once 0.8 s
    passed with no SIT event, so its decision time moves to beep_start.at + 0.8."""
    sits = [e for e in ev if e["type"] == "sit"]
    out = []
    for e in ev:
        if e["type"] != "beep_start":
            continue
        if any(s["t"] - 0.05 <= e["t"] <= s["at"] for s in sits):
            continue
        at = e["at"] + (0.8 if abs(e["freq"] - detect.SIT[0]) < 45 else 0.0)
        out.append({**e, "at": at})
    return out

def tones(x, sr):
    ev = detect.detect(x, sr)
    sit = next((e for e in sorted(ev, key=lambda e: e["at"]) if e["type"] == "sit"), None)
    beeps = _vm_beeps(ev)
    cands = ([{"label": "unavailable", "t": sit["at"], "why": "SIT"}] if sit else []) + \
            [{"label": "machine-vm", "t": b["at"], "why": "beep"} for b in beeps[:1]]
    return min(cands, key=lambda c: c["t"]) if cands else {"label": "notsure", "t": len(x) / sr, "why": "no tone"}

def fused(x, sr, phrases, min_greeting_words=7, speech=None, min_greeting_s=2.0, **kw):
    """speech: (t0, t1) spans a VAD would see, independent of STT (default: the phrases' own spans). v2 (Dec 18):
    a beep counts as voicemail when >= min_greeting_s of speech came before it, or none at all. v1 counted
    transcript words, so a short "Hello?" that STT dropped looked like 0 words and a phone chime became a beep."""
    ev = detect.detect(x, sr)
    sit = next((e for e in sorted(ev, key=lambda e: e["at"]) if e["type"] == "sit"), None)
    tr = transcript(phrases, **kw)
    cands = [tr]
    if sit:
        cands.append({"label": "unavailable", "t": sit["at"], "why": "SIT"})
    for b in _vm_beeps(ev):
        # a beep after only a few spoken words is more likely a phone sound on a person's side
        if speech is None:
            said = sum(len(p["text"].split()) for p in phrases if p["t1"] <= b["t"])
            ok = said >= min_greeting_words or said == 0
        else:
            secs = sum(max(0.0, min(t1, b["t"]) - t0) for t0, t1 in speech if t0 < b["t"])
            ok = secs >= min_greeting_s or secs == 0
        if ok:
            cands.append({"label": "machine-vm", "t": b["at"], "why": "beep"}); break
    return min(cands, key=lambda c: (c["label"] == "notsure", c["t"]))

# Strict variant: keywords taken only from how LiveKit's docs describe the categories (voicemail, "full mailbox",
# "out-of-service number"), not from this corpus's scripts. A lower bound for a text-only rules classifier.
VM_STRICT = re.compile(r"voice ?mail|leave (a )?message|message", re.I)
UNAV_STRICT = re.compile(r"mailbox is full|out of service|not in service", re.I)

def transcript_strict(phrases, **kw):
    global VM, UNAV
    old = VM, UNAV
    VM, UNAV = VM_STRICT, UNAV_STRICT
    try:
        return transcript(phrases, **kw)
    finally:
        VM, UNAV = old

def transcript_v1(phrases, **kw):
    """The Dec 17 rules with the held-out phrases (leaked). For the record only; never report it as evidence."""
    global VM, UNAV
    old = VM, UNAV
    VM, UNAV = VM_V1, UNAV_V1
    try:
        return transcript(phrases, **kw)
    finally:
        VM, UNAV = old
