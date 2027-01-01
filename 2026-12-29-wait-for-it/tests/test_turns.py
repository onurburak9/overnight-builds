import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import turns as T, policy as Q
def S(a, b, w=''): return dict(a=a, b=b, w=w.split())
def turn(*segs, kind='other'): return dict(id='x', segs=list(segs), kind=kind)
def test_segments_open_and_close_like_livekit():
    p = [0]*10 + [.9]*10 + [0]*7 + [.9]*5 + [0]*8 + [.9] + [0]*20      # 7 quiet steps don't close it, 8 do, one loud step opens nothing
    assert T.segments(p) == [(10*T.FRAME, 32*T.FRAME)]
def test_between_the_two_thresholds_speech_goes_on():
    assert T.segments([.9]*4 + [.4]*20 + [0]*9) == [(0, 24*T.FRAME)] and T.segments([.4]*20) == []
def test_shift_is_the_missing_start(): assert T.shift(49.06, 51.11) == 51.11 - 49.06 and T.shift(5, 4) == 0
def test_words_drop_noise(): assert T.words('[noise] okay <unk> [noise]') == ['okay', 'unk'] and T.words('[noise]') == []
def test_agent_okay_does_not_end_a_turn():
    c = [S(2, 3, 'three four nine'), S(4, 5, 'main street')]; a = [S(0, 1, 'what is your address'), S(3.4, 3.6, 'okay'), S(6, 7, 'thank you sir')]
    t, = T.build(c, a); assert len(t['segs']) == 2 and t['end'] == 5 and t['human'] == 1
def test_okay_after_the_last_word_is_when_the_human_answered():
    t, = T.build([S(2, 3, 'main street')], [S(0, 1, 'what is your address'), S(3.5, 3.7, 'okay'), S(6, 7, 'what is your phone number')]); assert t['human'] == .5
def test_what_is_dropped_is_counted():
    d = {}; T.build([S(.2, .5, 'hi'), S(8, 9, 'okay'), S(12, 13, 'bye bye now')], [S(0, 1, 'hello there'), S(5, 6, 'one moment please'), S(10, 11, 'goodbye then')], d)
    assert sorted(d.values()) == [1, 1, 1, 1], d
def test_ask_types():
    f = T.ask_type
    assert f('is there anything else i can help you with') == 'anything else' and f('hello my name is john how can i help you today') == 'how can I help'
    assert f('okay and what is your address patricia') == 'address' and f('what is the company name') == 'name' and f('which account would you like to check') == 'which one'
    assert f('thanks what is your phone number') == 'phone number' and f('one moment') == 'other' and f('what day would you like') == 'day'
def test_heard_dropped_and_waited():
    t = turn(S(0, 1, 'a'), S(2, 3, 'b'))
    r = Q.play(t, Q.fixed(.5), .2); assert (r['cut'], r['wasted'], round(r['wait'], 6), r['delay']) == (0, 0, .7, .5)       # heard at 1.7, caller goes on at 2.0
    assert Q.play(t, Q.fixed(.5), .7)['cut'] is None and Q.play(t, Q.fixed(.5), .7)['wasted'] == 1
    r = Q.play(t, Q.fixed(1.2), .7); assert r['cut'] is None and r['wasted'] == 0 and abs(r['delay'] - 1.2) < 1e-9
def test_noise_restarts_the_clock_but_is_no_one_to_cut_off():
    t = turn(S(0, 1, 'a'), S(1.6, 1.8), S(9, 9.2)); r = Q.play(t, Q.fixed(1.0), .5); assert r['cut'] is None and abs(r['delay'] - 1.8) < 1e-9
def test_noise_between_words_does_not_hide_a_cut_in():
    assert Q.play(turn(S(0, 1, 'a'), S(3, 3.1), S(5, 6, 'b')), Q.fixed(.5), .5)['cut'] == 0
def test_a_dropped_reply_starts_a_new_turn():
    seen = []; Q.play(turn(S(0, 1, 'a'), S(1.8, 3, 'b')), lambda t, j, s, g: seen.append((j, s)) or .5, .7); assert seen == [(0, 0), (1, 1)]
def test_nothing_is_faster_than_the_voice_detector(): assert Q.play(turn(S(0, 1, 'a')), Q.fixed(0), 0)['delay'] == Q.FLOOR
def test_word_times_ruler():
    x = [dict(at=[(0, 200), (300, 500), (1500, 1700)])]; assert T.spoken(x, 1) == [[1, 1.5], [2.5, 2.7]]
    t = dict(turn(S(1, 1.6, 'a'), S(2.4, 2.8, 'b')), spoken=[[1, 1.5], [2.5, 2.7]])
    r = Q.play(t, Q.fixed(.3), .1, 'words'); assert r['cut'] == 0 and abs(r['delay'] - .4) < 1e-9      # voice detector ends 0.1 s after the word
