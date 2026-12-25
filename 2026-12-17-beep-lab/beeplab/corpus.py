"""Build call openings: far-end audio as the agent hears it, plus exact ground truth.

Each call: answer at t=0, initial silence, phrases (with exact start/end), and for voicemail a gap
then a beep (or no beep), then recording silence. Labels: human / vm-beep / vm-no-beep / unavailable.
"""
import json, os, numpy as np
from . import tones, tones_heldout, tones_heldout2, tones_heldout3, phone, tts, scripts

SR = 16000
DEV_SPEAKERS = list(range(0, 900, 37))          # 25 speakers
HO_SPEAKERS = list(range(11, 900, 113))         # 8 speakers, disjoint from dev (11 mod 37 != 0)

def _speech(text, spk, rng):
    x, sr = tts.say(text, spk, speed=float(rng.uniform(0.9, 1.1)))
    return phone.resample(x, sr, SR)

# Fresh renders of the frozen held-out shapes (Dec 18, 1:17 run): same beep synths, scripts and speakers,
# a new seed, so the detector meets held-out draws nobody has looked at.
FRESH = {"heldoutB": "heldout", "heldout2B": "heldout2"}

def build_call(cid, rng, split="dev", gap=None):
    label = split; split = FRESH.get(split, split)
    S = scripts.DEV if split == "dev" else scripts.HELDOUT3 if split == "heldout3" else scripts.HELDOUT  # heldout2 reuses held-out scripts and speakers
    names = scripts.NAMES if split == "dev" else scripts.NAMES_HO3 if split == "heldout3" else scripts.NAMES_HO
    spk_pool = DEV_SPEAKERS if split == "dev" else ["alan", "amy"] if split == "heldout3" else HO_SPEAKERS
    # v2 (Dec 18): the channel gets its own generator, seeded before any length-dependent draw, so the noise
    # and loss draws (whose count follows the TTS audio length) can't shift the beep or script draws
    chan_rng = np.random.default_rng(int(rng.integers(2**32)))
    cat = ["human", "vm-beep", "vm-no-beep", "unavailable"][cid % 4]
    key = {"human": "human", "vm-beep": "vm", "vm-no-beep": "vm", "unavailable": "unavailable"}[cat]
    tmpl = S[key][int(rng.integers(len(S[key])))]
    name = names[int(rng.integers(len(names)))]
    spk = spk_pool[int(rng.integers(len(spk_pool)))]; spk = spk if isinstance(spk, str) else int(spk)
    name_spk = spk_pool[int(rng.integers(len(spk_pool)))]; name_spk = name_spk if isinstance(name_spk, str) else int(name_spk)
    parts, phrases, t = [], [], 0.0
    def add(x):
        nonlocal t
        parts.append(x.astype(np.float32)); t += len(x) / SR
    init_sil = float(rng.uniform(0.2, 1.2)) if key == "human" else float(rng.uniform(0.3, 2.0))
    add(np.zeros(int(SR * init_sil)))
    events = []
    for p in tmpl:
        if p == "<pause>":
            add(np.zeros(int(SR * rng.uniform(1.2, 2.2)))); continue
        if p == "<sit>":
            x = tones.sit(SR, int(rng.integers(3)))
            events.append({"type": "sit", "t0": t, "t1": t + len(x) / SR}); add(x)
            add(np.zeros(int(SR * 0.3))); continue
        if p == "<name>":
            x = _speech(name, name_spk, rng); text = name
        else:
            text = p.format(n=name); x = _speech(text, spk, rng)
        phrases.append({"text": text, "t0": t, "t1": t + len(x) / SR}); add(x)
        add(np.zeros(int(SR * rng.uniform(0.12, 0.45))))
    # trim last inter-phrase pause: greeting end = end of last phrase
    greet_end = phrases[-1]["t1"] if phrases else t
    parts_audio = np.concatenate(parts)[: int(SR * greet_end)]
    parts, t = [parts_audio], greet_end
    beep = None
    if cat == "vm-beep":
        g = float(rng.uniform(0.0, 3.0)) if gap is None else gap
        add(np.zeros(int(SR * g)))
        x, meta = {"dev": tones.dev_beep, "heldout": tones_heldout.heldout_beep, "heldout2": tones_heldout2.heldout2_beep, "heldout3": tones_heldout3.heldout3_beep}[split](rng, SR)
        beep = {"t0": t, "t1": t + len(x) / SR, "gap": g, **meta}; add(x)
        add(np.zeros(int(SR * 6.0)))
    elif cat == "vm-no-beep":
        add(np.zeros(int(SR * 6.0)))
    elif cat == "human":
        # the person waits for the agent; sometimes a phone notification sound on their side
        if rng.random() < 0.25:
            add(np.zeros(int(SR * rng.uniform(0.2, 0.8))))
            x = tones.notification(SR, rng); events.append({"type": "notification", "t0": t, "t1": t + len(x) / SR}); add(x)
        add(np.zeros(int(SR * 4.0)))
    else:
        add(np.zeros(int(SR * 2.0)))
    clean = np.concatenate(parts)
    if split == "dev":
        far = phone.channel(clean, SR, chan_rng, loss=float(rng.choice([0, 0, 0.01, 0.03])), noise_db=float(rng.uniform(-55, -40)))
    else:
        far = phone.channel(clean, SR, chan_rng, loss=float(rng.choice([0, 0.02, 0.05])), noise_db=float(rng.uniform(-45, -35)))
    truth = {"id": f"{label}-{cid:03d}", "split": label, "label": cat, "speaker": spk, "phrases": phrases,
             "greet_end": greet_end, "beep": beep, "events": events, "dur": len(far) / SR}
    return far, truth

def build(split, n, seed, outdir):
    import soundfile as sf
    os.makedirs(outdir, exist_ok=True)
    meta = []
    for i in range(n):
        # v2 (Dec 18): one generator per call, so a call's draws don't depend on earlier calls' audio length
        far, truth = build_call(i, np.random.default_rng([seed, i]), split)
        sf.write(os.path.join(outdir, truth["id"] + ".wav"), far, SR, subtype="PCM_16")
        meta.append(truth)
    with open(os.path.join(outdir, "truth.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta

if __name__ == "__main__":
    import sys
    split, n, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    m = build(split, n, seed, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", split))
    print(split, len(m), "calls")
