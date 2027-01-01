"""`words`: whose line is it? The steps are played by hand: h = a voice over the bar, . = none."""
import asyncio, sys; sys.path.insert(0, __file__.rsplit('/', 2)[0])
import pytest
from livekit.agents import stt
from calleronly import LoudVAD
from tests.test_session import Loud
F, I = stt.SpeechEventType.FINAL_TRANSCRIPT, stt.SpeechEventType.INTERIM_TRANSCRIPT
def play(script, live=True, known=True, chatty=True):
    """script: (state, steps, line or None, kind)"""
    v = LoudVAD(Loud(), live=live); v.bar.ref = 40. if known else None; v.talk.extend([chatty] * 30)
    async def events():
        for state, steps, text, *kind in script:
            if v.state == 'listening' != state: v.began = v.t
            v.state = state
            for c in steps: v.hits.append(60. if c == 'h' else 40.); v.t += 1
            if text: yield stt.SpeechEvent(type=kind[0] if kind else F, alternatives=[stt.SpeechData(language='en', text=text)])
        yield stt.SpeechEvent(type=stt.SpeechEventType.RECOGNITION_USAGE)
    async def go(): return [e.alternatives[0].text for e in [e async for e in v.words(events(), own=True)] if e.alternatives]
    return asyncio.run(go()), v
def test_the_room_alone_is_no_turn():
    said, v = play([('listening', '.' * 30, 'and now the weather')]); assert said == [] and v.dropped == ['and now the weather']
def test_in_a_room_that_only_makes_noise_a_faint_caller_still_counts(): assert play([('listening', '.' * 30, 'my name is ann')], chatty=False)[0] == ['my name is ann']
def test_said_twice_is_a_caller(): assert play([('listening', '.' * 30, 'yeah my name is mary smith'), ('listening', '.' * 30, 'Yeah, my name is Mary Smith.')])[0] == ['Yeah, my name is Mary Smith.']
def test_two_lines_of_the_room_then_the_caller():
    said, v = play([('listening', '.' * 30, 'and now'), ('listening', '.' * 30, 'the weather'), ('listening', '.' * 9 + 'hhh', 'yes')]); assert said == ['yes'] and v.dropped == ['and now the weather']
def test_a_line_the_caller_is_in_is_untouched(): assert play([('listening', '.' * 30 + 'hhh', 'sunny my name is ann')])[0] == ['sunny my name is ann']
def test_a_quiet_caller_gets_their_words_back_when_the_door_opens():
    v = LoudVAD(Loud(), live=True); v.bar.ref = 40.; v.talk.extend([True] * 30); got = []
    async def events():
        v.hits.extend([40.] * 30); v.t += 30
        yield stt.SpeechEvent(type=F, alternatives=[stt.SpeechData(language='en', text='hello')]); await asyncio.sleep(.25); assert not got and v.dropped == ['hello']; v.bar.open = True; await asyncio.sleep(.25); assert got == ['hello']
        yield stt.SpeechEvent(type=F, alternatives=[stt.SpeechData(language='en', text='are you there')])
    async def go():
        async for e in v.words(events(), own=True): got.append(e.alternatives[0].text)
    asyncio.run(go()); assert got == ['hello', 'are you there'] and not v.dropped
def test_a_line_of_the_room_is_gone_for_good_once_the_agent_speaks():
    said, v = play([('listening', '.' * 30, 'and now'), ('speaking', 'h' * 9, 'wait')]); assert said == ['wait'] and v.dropped == ['and now']
@pytest.mark.parametrize('state', ['speaking', 'waiting', 'paused', 'thinking'])
def test_the_room_does_not_count_while_the_agent_has_the_floor(state):
    said, v = play([(state, '.' * 40, 'and now the weather')]); assert said == [] and v.dropped == ['and now the weather']
def test_the_caller_counts(): assert play([('speaking', '.' * 10 + 'h' * 8, 'no wait')])[0] == ['no wait']
def test_a_short_bang_does_not(): assert play([('speaking', '.' * 10 + 'h' * 5, 'bang')])[0] == []
def test_a_line_from_before_the_agent_spoke_is_kept_for_the_next():
    said, v = play([('listening', 'h' * 30, None), ('speaking', '.' * 90, 'my number is'), ('speaking', 'h' * 10, 'four one five')]); assert said == ['my number is four one five'] and v.dropped == []
@pytest.mark.parametrize('state', ['waiting', 'thinking'])
def test_last_words_that_come_in_late_still_change_the_answer(state): assert play([('listening', 'h' * 30, None), (state, '.' * 9, 'three eleven')])[0] == ['three eleven']
def test_kept_lines_wait_for_the_callers_turn_too():
    assert play([('listening', 'h' * 30, None), ('speaking', '.' * 90, 'my number is'), ('listening', 'h' * 9, 'hello')])[0] == ['my number is hello']
def test_old_sound_does_not_count_twice():
    assert play([('speaking', 'h' * 10, 'stop'), ('paused', '.' * 20, 'sunny with some rain')])[0] == ['stop']
def test_drafts_follow_the_same_rule(): assert play([('speaking', '.' * 40, 'and now', I), ('speaking', 'h' * 9, 'no', I)])[0] == ['no']
def test_nothing_is_dropped_before_the_room_is_known(): assert play([('speaking', '.' * 40, 'hello')], known=False)[0] == ['hello']
def test_log_only_drops_nothing_but_counts():
    said, v = play([('speaking', '.' * 40, 'and now the weather')], live=False); assert said == ['and now the weather'] and v.dropped == said

def test_two_lines_that_arrive_together_both_count(): assert play([('paused', 'h' * 30, 'stop'), ('paused', '.', 'that is the wrong address')])[0] == ['stop', 'that is the wrong address']
def test_kept_words_come_out_when_the_agent_has_finished_even_if_nobody_says_more():
    v = LoudVAD(Loud(), live=True); v.bar.ref = 40.; v.talk.extend([True] * 30); got = []
    async def events():
        v.hits.extend([60.] * 30); v.t += 30; v.began = v.t; v.state = 'speaking'; v.hits.extend([40.] * 90); v.t += 90
        yield stt.SpeechEvent(type=F, alternatives=[stt.SpeechData(language='en', text='cancel my order')]); await asyncio.sleep(.25); assert not got; v.state = 'listening'; await asyncio.sleep(.25); assert got == ['cancel my order']
    async def go():
        async for e in v.words(events(), own=True): got.append(e.alternatives[0].text)
    asyncio.run(go()); assert got == ['cancel my order'] and not v.dropped
class Handle:
    """What the agent was saying when it was paused."""
    def __init__(self, free=True): self.allow_interruptions, self.interrupted = free, False
    def interrupt(self): self.interrupted = True
def paused(steps, *, live=True, free=True, kind=I):
    v = LoudVAD(Loud(), live=live); v.bar.ref = 40.; v.state = 'paused'; v._said = Handle(free)
    async def events(): v.hits.extend([60. if c == 'h' else 40. for c in steps]); v.t += len(steps); yield stt.SpeechEvent(type=kind, alternatives=[stt.SpeechData(language='en', text='no the other one')])
    async def go(): return [e async for e in v.words(events())]
    asyncio.run(go()); return v._said.interrupted
def test_words_of_a_caller_who_stopped_the_agent_end_its_sentence_for_good(): assert paused('h' * 9) and paused('h' * 9, kind=F)      # or it goes on with it just before their line is finished
def test_the_rooms_words_do_not(): assert not paused('.' * 30)
def test_nor_in_log_only_or_when_it_may_not_be_stopped(): assert not paused('h' * 9, live=False) and not paused('h' * 9, free=False)
@pytest.mark.parametrize('chatty', [False, True])
def test_late_words_stop_a_reply_that_has_just_begun(chatty):      # "my name is Ann" (reply begins) "and I lost my card": one answer to all of it, not two
    assert play([('listening', 'h' * 30, None), ('speaking', '.' * 20, 'and I lost my card')], chatty=chatty)[0] == ['and I lost my card']
    said, v = play([('listening', 'h' * 30, None), ('speaking', '.' * 90, 'and I lost my card')], chatty=chatty); assert said == [] and v._late      # too late to begin again: kept
    assert play([('listening', '.' * 30, None), ('speaking', '.' * 20, 'faint words from next door')], chatty=chatty)[0] == []
