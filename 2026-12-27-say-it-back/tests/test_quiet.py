"""Silence: the caller says nothing, or a short "yes" never reaches the transcript."""
from sayback.flow import Capture
from tests.test_livekit import call

def test_asks_again_when_nothing_is_heard():
    r, said = call(["P A B 4", [1.0], "yes"], policy="readback", quiet_wait=0.6)
    assert (r.value, r.status) == ("PAB4", "confirmed"), said
    assert said[2].startswith("Sorry, I didn't hear you. I have P"), said
def test_gives_up_after_two_repeats_and_keeps_what_it_has():
    r, said = call(["P A B 4"], policy="readback", quiet_wait=0.5)
    assert (r.value, r.status) == ("PAB4", "unresolved") and len(said) == 4, said
def test_silence_from_the_start():
    r, said = call([], policy="readback", quiet_wait=0.4); assert (r.value, r.status) == ("", "unresolved") and len(said) == 3, said
def test_can_be_switched_off():
    import asyncio, pytest
    with pytest.raises(asyncio.TimeoutError): call(["P A B 4"], policy="readback", quiet_wait=0)
def test_a_reply_starts_the_count_again():
    r, said = call(["P A B 4", [1.0], "hmm", [1.0], "yes"], policy="readback", quiet_wait=0.6); assert r.status == "confirmed", said
def test_waiting_for_the_second_half_is_not_silence():
    r, said = call([["4 1 5", 1.0, "2 3 4"], "yes"], kind="digits", length=6, policy="readback", quiet_wait=0.5); assert (r.value, r.status) == ("415234", "confirmed") and len(said) == 2, said
def test_respelling_with_the_right_length_beats_a_first_hearing_with_the_wrong_one():
    c = Capture(kind="code", policy="second+ask", length=4); c.start(); assert "expected 4" in c.on_answer("Exi Sixty one").say
    s = c.on_answer("X is in X-ray, I is in India, 6-1."); assert c.value == "XI61" and s.expect == "yesno"

def yesno(value, *answers):
    c = Capture(kind="name", policy="readback"); c.value = value; c._mode = "yesno"; return c, [c.on_answer(a) for a in answers]
def test_a_correction_whose_no_was_lost_still_gets_a_question():        # all three written by Parakeet in whole calls, development speakers
    for t in ("So its P is in Peter.", "Noah's P is in Peter.", "No, it's P is in P here."):
        assert yesno("TITTSBURGH", t)[1][0].say == "Was the first letter T as in Texas, or P as in Peter?", t
def test_naming_a_letter_that_is_there_is_not_a_correction():
    assert yesno("TITTPA", "P is in Peter")[1][0].say == "Is that right, yes or no?"
def test_does_not_ask_about_a_letter_the_caller_has_just_kept():
    c, s = yesno("SEMDLE", "No, it's Peace and Peter.", "He is in Edward."); assert "second letter" in s[0].say and s[1].expect == "yesno"
    s = c.on_answer("No, it's Peace and Peter."); assert "second letter" not in s.say, s

def agreed(value, text, **kw):
    c = Capture(policy="second+ask", **kw); c.start(); s = c.on_answer(text, second=text); assert c.value == value; return s.status == "agreed"
def test_agreeing_is_not_enough_for_letters_that_rhyme_with_b():
    assert not agreed("KWVAG266", "K W V A G 2 6 6", kind="code", length=8)
    assert agreed("KWAL266", "K W A L 2 6 6", kind="code", length=7) and agreed("4155", "4 1 5 5", kind="digits", length=4)
    assert agreed("BAKER", "B A K E R", kind="name", known={"BAKER": 1.0}) and not agreed("BAKER", "B A K E R", kind="name", known={})
def test_one_wrong_guess_about_the_place_is_enough():
    c, s = yesno("MEADOWGATE", "No, it's V as in Virginia.", "He is an Edward.", "No, it's V as in Virginia."); assert "or V as in Virginia" in s[0].say and "once more" in s[2].say, s
def test_a_yes_that_was_not_written_down_is_asked_again_sooner():
    import asyncio, time
    from livekit.agents import Agent, AgentSession
    from sayback.livekit_task import SayItBackTask
    from tests.test_livekit import Ear, Silence
    from livekit.agents import stt
    async def main():
        ear, said = Ear(), []; out = asyncio.get_running_loop().create_future()
        class Host(Agent):
            async def on_enter(self): out.set_result(await SayItBackTask(policy="readback", quiet_wait=9))
        s = AgentSession(stt=ear, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
        s.on("conversation_item_added", lambda e: said.append((time.time(), e.item.text_content)) if e.item.type == "message" and e.item.role == "assistant" else None)
        s.input.audio = Silence(); await s.start(Host(instructions="")); await asyncio.sleep(0.3); ear.hears("P A B 4"); await asyncio.sleep(0.8)
        t = time.time(); ear.hears(""); await asyncio.sleep(3); ear.hears("yes"); r = await asyncio.wait_for(out, 5); await s.aclose(); return r, said, t
    r, said, t = asyncio.run(main()); assert r.status == "confirmed" and said[-1][1].startswith("Sorry, I didn't hear you") and 1.5 < said[-1][0] - t < 3, said

def test_echoing_a_correction_already_made_changes_nothing():
    c = Capture(kind="code", policy="readback"); c.value = "AVD4"; c._mode = "yesno"
    s = c.on_answer("V as in Virginia"); assert c.value == "AVD4" and s.say == "Is that right, yes or no?"
def test_the_words_let_me_finish_do_not_count_as_heard():
    from tests.test_livekit_audio import call as spoken
    r, said = spoken([(2.6, "4 1 5 5 5 5 1 2 3 4"), (0.7, "yeah"), (2.9, "yeah"), (6.0, "yes")], kind="digits", length=10, policy="readback")
    assert [s.startswith("Let me finish") for s in said] == [False, False, True, True] and r.status == "confirmed", said
def test_an_answer_during_a_slow_reading_waits_its_turn():
    import asyncio
    async def slow(text): await asyncio.sleep(1.2)
    r, said = call(["hello what", ["A B", 2.6, "C D 4 5"], "yes"], kind="code", length=4, policy="readback", late_wait=0.5, reader=slow, quiet_wait=5); assert r.status == "unresolved", said
