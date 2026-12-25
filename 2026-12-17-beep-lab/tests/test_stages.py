from beeplab.stages import AMDStages

def run(s, until, step=0.1):
    out = []
    t = 0.0
    while t <= until:
        a = s.tick(round(t, 2))
        if a: out.append((a, round(t, 2)))
        t += step
    return out

def test_stage_holds_through_wait_and_uncertain():
    s = AMDStages(); s.turn("machine-ivr", 1.0); s.turn("wait", 2.0); s.turn("uncertain", 3.0)
    assert s.stage == "machine-ivr" and s.done is None

def test_human_completes():
    s = AMDStages(); s.turn("machine-vm", 1.0); s.turn("human", 2.0)
    assert s.done == "human" and s.reason == "finished"

def test_unavailable_completes_and_cancels_speech():
    s = AMDStages(); s.turn("machine-unavailable", 2.0)
    assert s.done == "machine-unavailable" and ("cancel_speech", 2.0) in s.actions

def test_three_uncertain_ends():
    s = AMDStages(); [s.turn("uncertain", t) for t in (1, 2, 3)]
    assert s.reason == "max_uncertain_turns"

def test_voicemail_left_at_most_once():
    s = AMDStages(wait_for_beep=False); s.turn("machine-vm", 3.0)
    acts = run(s, 9.0)
    assert [a for a, _ in acts].count("leave_voicemail") == 1

def test_gated_while_machine_talks():
    s = AMDStages(wait_for_beep=False); s.turn("machine-vm", 1.0); s.audio("speech_start", 1.2)
    assert all(s.tick(t / 10) is None for t in range(12, 60))

def test_idle_timeout_and_timeout():
    s = AMDStages(); s.turn("wait", 0.5); run(s, 11.0)
    assert s.reason == "idle_timeout"
    s2 = AMDStages(idle_timeout=100); s2.tick(60.0)
    assert s2.reason == "timeout"

def test_beep_releases_message_at_once():
    s = AMDStages(); s.turn("machine-vm", 3.0); s.audio("beep", 4.0)
    acts = run(s, 6.0)
    assert acts[0] == ("leave_voicemail", 4.0)

def test_without_beep_waits_silence_plus_grace():
    s = AMDStages(); s.turn("machine-vm", 3.0)
    acts = run(s, 9.0)
    assert acts[0][0] == "leave_voicemail" and abs(acts[0][1] - 6.5) < 0.11

def test_livekit_like_mode_speaks_after_silence():
    s = AMDStages(wait_for_beep=False); s.turn("machine-vm", 3.0)
    acts = run(s, 9.0)
    assert abs(acts[0][1] - 4.5) < 0.11

def test_restart_on_late_beep_once():
    s = AMDStages(grace=0.0, restart_on_beep=True); s.turn("machine-vm", 3.0); s.audio("speech_end", 3.0)
    acts = run(s, 5.0)
    assert acts == [("leave_voicemail", 4.5)]
    s.audio("beep", 6.0); s.audio("beep", 6.5)
    acts = run(s, 12.0)
    assert [a for a, _ in acts] == ["restart_voicemail"]        # once, even after a second beep

def test_no_restart_without_the_option_or_after_listen():
    s = AMDStages(grace=0.0); s.turn("machine-vm", 3.0); s.audio("speech_end", 3.0); run(s, 5.0)
    s.audio("beep", 6.0); assert run(s, 8.0) == []
    s = AMDStages(grace=0.0, restart_on_beep=True, listen=2.0); s.turn("machine-vm", 3.0); s.audio("speech_end", 3.0); run(s, 5.0)
    s.audio("beep", 7.0); assert run(s, 9.0) == []

def test_no_restart_after_the_call_is_done():
    s = AMDStages(grace=0.0, restart_on_beep=True, listen=10.0); s.turn("machine-vm", 3.0); s.audio("speech_end", 3.0)
    for k in range(int(3.0 / 0.02), int(5.0 / 0.02)):
        s.tick(k * 0.02)
    assert s.vm_played
    s.audio("beep", 5.5)
    s._finish("machine-vm", "timeout", 5.51)
    assert s.tick(5.6) is None and not s.restarted
