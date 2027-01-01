"""Inside a real AgentSession; scripted lines, no model, no cloud."""
import asyncio, os, sys, pytest; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from livekit.agents import Agent, AgentSession, inference
from waitfor.patience import Patience
def run(fn, **kw):
    async def main():
        s = AgentSession(turn_handling=kw or {'turn_detection': inference.TurnDetector(version='v1-mini')})
        await s.start(Agent(instructions=''))
        now = lambda: (s._activity._audio_recognition._endpointing.min_delay, s._activity._audio_recognition._endpointing.max_delay)
        try: return await fn(s, now)
        finally: await s.aclose()
    return asyncio.run(main())
async def say(s, line, interrupted=False):
    from livekit.agents import llm
    s._conversation_item_added(llm.ChatMessage(role='assistant', content=[line], interrupted=interrupted)); await asyncio.sleep(0)
def words(s, text, final=True):
    from livekit.agents import UserInputTranscribedEvent as E
    s.emit('user_input_transcribed', E(transcript=text, is_final=final))
NORMAL, HOLD = (.3, 2.5), (2.5, 4.0); SHORT = NORMAL      # complete: LiveKit's own wait again, never less
FULL = '733 First Street, Forest Ranch, Oregon 40779'
def steps(lines, live=True, block=None, **kw):
    """lines: 'A: ...' the agent, 'C: ...' the caller, 'c: ...' words still coming in. -> the delays in force after each"""
    async def f(s, now):
        p = Patience(s, live=live); out = []; cm = p.asking(block) if block else None
        if cm: cm.__enter__()
        for l in lines:
            if l[0] == 'A': await say(s, l[3:])
            else: words(s, l[3:], l[0] == 'C')
            out.append(now())
        if cm: cm.__exit__(None, None, None); out.append(now())
        return out
    return run(f, **kw)
def test_holds_from_the_first_digit_until_the_zip_code_then_goes_back():
    assert steps(['A: Sure. What is your address?', 'C: sure it is', 'c: seven', 'C: 733 First Street', 'C: Forest Ranch, Oregon 40779', 'A: Thanks. Which card is it?', 'C: the 2nd one']) == [NORMAL, NORMAL, HOLD, HOLD, SHORT, NORMAL, NORMAL]
def test_log_only_changes_nothing():
    async def f(s, now): p = Patience(s); await say(s, 'What is your phone number?'); words(s, '425'); return now(), list(p.changes), type(s._activity._audio_recognition._endpointing).__name__
    assert run(f) == (NORMAL, [('phone number', 'hold')], 'BaseEndpointing')
def test_a_retry_is_held_like_the_first_try():
    assert steps([f'C: {FULL}', 'A: Sorry, what is your full address again?', 'C: seven three three', 'A: Go ahead.', 'C: first street', 'A: Is that right?', 'C: yes'], block='address') == [SHORT, NORMAL, HOLD, HOLD, HOLD, NORMAL, NORMAL, NORMAL]
def test_reading_it_back_and_questions_from_the_caller_are_answered_at_once():
    assert steps(['A: What is your address?', 'C: why do you need it', 'A: To send the card. What is your address?', f'C: {FULL}', 'A: I have 733 First Street as your address, is that right?', 'C: yes']) == [NORMAL, NORMAL, NORMAL, SHORT, NORMAL, NORMAL]
def test_a_correction_opens_it_again():
    assert steps([f'C: {FULL}', 'C: no wait, 735'], block='address')[:2] == [SHORT, HOLD]
def test_say_that_again_keeps_the_question():
    assert steps(['A: What is your phone number?', 'C: 425 507', 'A: Sorry, could you repeat that?', 'C: 425 507']) == [NORMAL, HOLD, NORMAL, HOLD]
def test_reply_cut_short_keeps_what_was_said():
    async def f(s, now): Patience(s, live=True); await say(s, 'What is your phone number?'); words(s, '425 507'); await say(s, 'Okay, so', True); a = now(); words(s, '7561'); return a, now()
    assert run(f) == (HOLD, SHORT)
def test_blocks_inside_blocks_keep_their_own_place():
    async def f(s, now):
        p = Patience(s, live=True); r = []
        with p.asking('address'):
            words(s, FULL); r.append(now())
            with p.asking('phone number'): r.append(now()); words(s, '425'); r.append(now())
            r.append(now())
        return r + [now()]
    assert run(f) == [SHORT, NORMAL, HOLD, SHORT, NORMAL]
def test_error_inside_still_resets():
    async def f(s, now):
        p = Patience(s, live=True)
        with pytest.raises(ValueError):
            with p.asking('address'): words(s, '733'); raise ValueError
        return now()
    assert run(f) == NORMAL
def test_unknown_question_is_refused():
    async def f(s, now):
        with pytest.raises(KeyError):
            with Patience(s).asking('shoe size'): pass
    run(f)
def test_your_own_delays_are_kept():
    async def f(s, now): p = Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733'); a = now(); p.close(); return a, now(), dict(s._opts.endpointing_overrides)
    assert run(f, turn_detection=inference.TurnDetector(version='v1-mini'), endpointing={'min_delay': .6, 'max_delay': 4.5}) == ((2.5, 4.5), (.6, 4.5), {'min_delay': .6, 'max_delay': 4.5})
def test_a_second_one_replaces_the_first():
    async def f(s, now):
        a = Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733'); b = Patience(s, live=True); r = [now()]
        await say(s, 'What is your address?'); words(s, '733'); r.append(now()); await say(s, 'Which card?'); return r + [now(), a.state]
    assert run(f) == [NORMAL, HOLD, NORMAL, 'normal']
def test_settings_changed_in_the_middle_of_a_call():
    async def f(s, now):
        Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733'); s.update_options(endpointing_opts={'min_delay': .7, 'max_delay': 3.0}); words(s, 'first street'); a = now(); await say(s, 'Which card?'); return a, now()
    assert run(f) == (HOLD, (.7, 3.0))
def test_what_dynamic_mode_learned_survives():
    async def f(s, now):
        e = s._activity._audio_recognition._endpointing; Patience(s, live=True)
        for a, b in ((0, 1), (1.8, 2.5), (3.4, 4)): e.on_start_of_speech(a); e.on_end_of_speech(b)
        learned = now(); await say(s, 'What is your address?'); words(s, '733'); held = now(); await say(s, 'Which card?'); return learned, held, now()
    learned, held, after = run(f, turn_detection=inference.TurnDetector(version='v1-mini'), endpointing={'mode': 'dynamic', 'min_delay': .3, 'max_delay': 2.5}); assert learned == after and learned[0] > .3 and held == HOLD
def test_does_nothing_when_you_end_turns_yourself():
    assert steps(['A: What is your address?', 'C: 733'], turn_detection='manual')[0] == steps(['A: What is your address?', 'C: 733'], turn_detection='manual')[1]
def test_does_nothing_when_livekit_has_moved_its_delays(caplog):
    async def f(s, now):
        Patience(s, live=True); await say(s, 'What is your address?'); r = s._activity._audio_recognition; keep = r._endpointing; r._endpointing = None; words(s, '733'); words(s, 'first'); r._endpointing = keep; return now()
    assert run(f) == NORMAL and sum('somewhere else' in m for m in caplog.messages) == 1
def test_before_the_session_starts():
    async def main():
        s = AgentSession(turn_handling={'turn_detection': inference.TurnDetector(version='v1-mini')}); p = Patience(s, live=True)
        with p.asking('address'):
            await s.start(Agent(instructions='')); words(s, '733'); e = s._activity._audio_recognition._endpointing; r = (e.min_delay, e.max_delay)
        await s.aclose(); return r
    assert asyncio.run(main()) == HOLD
async def hear(s, text, limit=6):
    """A final transcript arrives half a second after the last word; -> seconds from the last word to LiveKit's decision (its own code path)."""
    import time
    from livekit.agents import stt
    r = s._activity._audio_recognition; end = time.time(); r._last_speaking_time = end; r._speech_start_time = end - 1; got = asyncio.get_running_loop().create_future(); real = r._hooks.on_end_of_turn
    r._hooks.on_end_of_turn = lambda i: (got.done() or got.set_result(time.time() - end), real(i))[1]
    await asyncio.sleep(.5); r._process_stt_event(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language='en', text=text)]))
    try: return await asyncio.wait_for(got, limit)
    finally: r._hooks.on_end_of_turn = real
@pytest.mark.parametrize('ask,text,lo,hi', [
    ('What is your address?', 'seven three three first street', 1.9, 2.4), ('What is your address?', FULL, .45, .9), ('What is your address?', 'why do you need it', .45, .9), ('What is your email address?', 'onions at example dot com', .45, .9),
    ('What is your phone number?', 'four two five, five zero seven', 1.9, 2.4), ('What is your phone number?', 'four two five five zero seven seven five six one', .45, .9), ('Can you repeat the zip code?', '40779', .45, .9), ('Is 733 First Street your address, is that right?', 'yes', .45, .9)])
def test_livekit_decides_late_only_while_a_number_is_half_there(ask, text, lo, hi):
    async def f(s, now): p = Patience(s, hold={'address': 2.0, 'zip code': 2.0, 'phone number': 2.0}, live=True); await say(s, ask); return await hear(s, text)
    d = run(f, turn_detection='vad'); assert lo <= d <= hi, d
@pytest.mark.parametrize('own', [None, {'min_delay': .4, 'max_delay': 1.0}])
def test_inside_a_task_with_or_without_its_own_delays(own):
    """An AgentTask gets an activity of its own; the wait must reach it, and the agent before and after keep theirs."""
    from livekit.agents import AgentTask
    seen = []; at = lambda s: (s._activity._audio_recognition._endpointing.min_delay, s._activity._audio_recognition._endpointing.max_delay)
    class Ask(AgentTask[str]):
        def __init__(self): super().__init__(instructions='', **({'turn_handling': {'endpointing': own}} if own else {}))
        async def on_enter(self): seen.append(at(self.session)); words(self.session, '733'); seen.append(at(self.session)); self.complete('ok')
    class Front(Agent):
        def __init__(self): super().__init__(instructions=''); self.done = asyncio.Event()
        async def on_enter(self):
            with Patience(self.session, live=True).asking('address'): await Ask()
            self.done.set()
    async def main():
        s = AgentSession(turn_handling={'turn_detection': inference.TurnDetector(version='v1-mini')}); a = Front(); await s.start(a); await asyncio.wait_for(a.done.wait(), 10); r = at(s); await s.aclose(); return r
    assert asyncio.run(main()) == NORMAL and seen == [(.4, 1.0) if own else NORMAL, HOLD]
def test_words_said_over_the_question_count():
    async def f(s, now): Patience(s, live=True); words(s, '425 507'); await say(s, 'What is your phone number, and', True); a = now(); words(s, '425 507 7561'); return a, now()
    assert run(f) == (HOLD, NORMAL)
def test_a_handoff_ends_the_question():
    async def f(s, now): p = Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733'); a = now(); s.update_agent(Agent(instructions='')); await asyncio.sleep(.3); words(s, '2 cards please'); return a, now(), p.kind
    assert run(f) == (HOLD, NORMAL, None)
def test_delays_replaced_in_mid_hold_are_covered_again_when_the_caller_stops():
    async def f(s, now): Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733'); s.update_options(endpointing_opts={'min_delay': .7, 'max_delay': 3.0}); a = now(); s.emit('user_state_changed', None); return a, now()
    assert run(f) == ((.7, 3.0), HOLD)
def test_a_block_leaves_nothing_behind():
    async def f(s, now):
        p = Patience(s, live=True); await say(s, 'What is your address?'); words(s, '733 First Street')
        with p.asking('address'): words(s, FULL)
        return now(), p.kind
    assert run(f) == (NORMAL, None)
def test_closed_sessions_are_let_go():
    import gc, weakref
    async def one(): s = AgentSession(turn_handling={'turn_detection': 'vad'}); Patience(s, live=True); await s.start(Agent(instructions='')); await s.aclose(); return weakref.ref(s)
    async def main(): r = [await one() for _ in range(3)]; await asyncio.sleep(.1); gc.collect(); return [x() is None for x in r]
    assert asyncio.run(main()) == [True] * 3
@pytest.mark.parametrize('ask', ['What is your address?', 'What is your phone number?', 'Can you repeat the zip code?'])
def test_never_shorter_than_your_own_settings(ask):
    """Random talk: whatever it makes of it, both delays stay at or above the session's own."""
    import random
    async def f(s, now):
        Patience(s, live=True); r = random.Random(1); V = 'one two seven forty oh double 425 507 7561 40779 main street oregon OR zip no wait sorry yes apartment +1 hundred'.split(); low = [9, 9]
        for i in range(400):
            if r.random() < .15: await say(s, r.choice([ask, 'Okay.', 'Which card?', 'Sorry, say that again?']), r.random() < .3)
            else: words(s, ' '.join(r.choices(V, k=r.randint(1, 5))), r.random() < .6)
            a = now(); low = [min(low[0], a[0]), min(low[1], a[1])]
        return low
    assert run(f) == [.3, 2.5]
