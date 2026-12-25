import numpy as np
from beeplab import classify, policies, tones, phone, detect

SR = 16000
P = lambda text, t0, t1: {"text": text, "t0": t0, "t1": t1}

def test_transcript_vm_keywords():
    r = classify.transcript([P("Hi, you've reached Sam.", 0.5, 1.6), P("Please leave a message after the tone.", 1.8, 3.6)])
    assert r["label"] == "machine-vm" and abs(r["t"] - (3.6 + 0.8)) < 1e-6

def test_transcript_short_human():
    assert classify.transcript([P("Hello?", 0.4, 0.9)])["label"] == "human"

def test_transcript_unavailable():
    assert classify.transcript([P("The number you have dialed is not in service.", 1.5, 4.0)])["label"] == "unavailable"

def test_transcript_turn_split_by_endpoint():
    # "Hi, this is Sam." then a 0.2 s pause and more vm text: one turn, so not called human early
    r = classify.transcript([P("Hi, this is Sam.", 0.5, 1.4), P("Sorry I missed you.", 1.6, 2.6), P("Leave a message.", 2.8, 3.8)])
    assert r["label"] == "machine-vm"

def _call(parts):
    return phone.channel(np.concatenate(parts).astype(np.float32), SR, np.random.default_rng(0))

def test_asterisk_long_greeting_is_machine():
    rng = np.random.default_rng(1)
    speech = (0.3 * rng.standard_normal(SR * 3)).astype(np.float32)     # 3 s of loud noise = long greeting
    x = _call([np.zeros(SR // 2, np.float32), speech, np.zeros(SR, np.float32)])
    assert classify.asterisk(x, SR, adaptive=True)["label"] == "machine-vm"

def test_tones_sit_is_unavailable():
    x = _call([np.zeros(SR // 2, np.float32), tones.sit(SR), np.zeros(SR, np.float32)])
    assert classify.tones(x, SR)["label"] == "unavailable"

def test_fused_beep_after_two_words_is_not_vm():
    x = _call([np.zeros(SR, np.float32), np.zeros(SR // 2, np.float32), tones.sine(1200, 0.3, SR), np.zeros(SR * 2, np.float32)])
    r = classify.fused(x, SR, [P("Hello there?", 0.3, 1.0)])
    assert r["label"] == "human"

def test_policies_wait_for_beep():
    ev = [{"type": "beep_end", "t": 5.0, "at": 5.02, "start": 4.6, "freq": 1000}]
    ph = [P("Leave a message after the tone.", 1.0, 3.0)]
    assert policies.lk_silence(ph, ev) == 4.5                  # starts before the beep ends: clipped
    assert abs(policies.beep(ph, ev) - 5.25) < 1e-9
    assert abs(policies.fused(ph, ev) - 5.25) < 1e-9

def test_policy_fallback_without_beep():
    ph = [P("Leave a message.", 1.0, 2.0)]
    assert policies.beep(ph, [], fallback=3.5) == 5.5
    assert policies.fused(ph, []) == 3.5                       # no promise of a tone -> 1.5 s like LiveKit

def test_split_beep_chains_into_one():
    ev = [{"type": "beep_end", "t": 4.8, "at": 4.82, "start": 4.6, "freq": 1000},
          {"type": "beep_end", "t": 5.1, "at": 5.12, "start": 4.9, "freq": 1000}]
    assert abs(policies.beep([P("Leave a message.", 1.0, 3.0)], ev) - 5.35) < 1e-9

def test_fused_chime_after_dropped_hello_stays_not_vm():
    """v2 fused: STT dropped a 0.6 s "Hello?" (no words), then a phone chime. Speech timing says a person spoke briefly,
    so the chime is not a voicemail beep."""
    import numpy as np
    from beeplab import classify, tones
    SR = 16000
    x = np.zeros(SR * 6, np.float32); i = int(SR * 1.6); b = tones.sine(1000, 0.3, SR); x[i:i + len(b)] = b
    r = classify.fused(x, SR, [], speech=[(0.5, 1.1)])
    assert r["label"] != "machine-vm"
    r2 = classify.fused(x, SR, [], speech=[])     # no speech at all, then a beep: voicemail
    assert r2["label"] == "machine-vm"

def test_beep_restart_restarts_after_a_late_beep():
    from beeplab import policies
    ph = [{"text": "leave a message", "t0": 1.0, "t1": 2.0}]
    late = [{"type": "beep_start", "t": 7.0, "at": 7.1}, {"type": "beep_end", "t": 7.5, "at": 7.52, "start": 7.0}]
    assert policies.beep(ph, late) == 5.5                       # falls back at 2.0 + 3.5, the late beep clips it
    assert policies.beep_restart(ph, late) >= 7.5 and policies.restarted(ph, late)
    assert policies.beep_restart(ph, []) == 5.5 and not policies.restarted(ph, [])
