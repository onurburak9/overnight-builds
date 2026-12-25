"""Beep-free negative audio (>= 10 min) through the same phone channel: hold music, DTMF, ringback,
appliance beeps, line noise, and speech-only call openings (human and voicemail greetings without the beep)."""
import numpy as np
from . import tones, phone
SR = 16000

def build(seed=303, with_speech=True):
    rng = np.random.default_rng(seed)
    clips = []
    def add(name, x):
        clips.append((name, phone.channel(x.astype(np.float32), SR, rng, noise_db=float(rng.uniform(-50, -38)))))
    for i in range(20):
        add("hold_music", tones.hold_music(SR, 15.0, rng))
    for i in range(10):
        add("dtmf", tones.dtmf("".join(rng.choice(list("0123456789*#"), 10)), SR))
    for i in range(5):
        add("ringback_us", tones.ringback_us(SR, 3))
        add("ringback_uk", tones.ringback_uk(SR, 5))
    for i in range(10):
        add("appliance", np.concatenate([tones.appliance_beep(SR, rng), np.zeros(SR, np.float32)]))
    for i in range(5):
        add("line_noise", np.zeros(SR * 10, np.float32))
    # v2 (Dec 18, review M2): the human-side items A1 lists, so negatives reach >= 10 min. These are scored
    # under their own names: a notification chime IS a tone, and the detector alone is expected to fire on it.
    for i in range(12):
        add("notification", np.concatenate([np.zeros(SR // 2, np.float32), tones.notification(SR, rng), np.zeros(SR * 2, np.float32)]))
    if with_speech:
        from . import tts
        for i in range(8):
            spk = int(rng.choice(list(range(0, 900, 37))))
            a, sr = tts.say("Hello?", spk); a = phone.resample(a, sr, SR)
            add("hello_pause_hello", np.concatenate([a, np.zeros(int(SR * rng.uniform(1.2, 2.5)), np.float32), a, np.zeros(SR, np.float32)]))
    total = sum(len(x) for _, x in clips) / SR / 60
    return clips, total
