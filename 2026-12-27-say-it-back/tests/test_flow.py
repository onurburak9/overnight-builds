import pytest
from sayback.flow import Capture, chunks, spell, yes_no
from sayback.spoken import parse
def run(c, *answers):
    s = c.start()
    for a in answers: s = c.on_answer(a)
    return s
def test_chunks():
    assert chunks("4150231234") == ["415", "023", "1234"]; assert chunks("RQZH4") == ["RQZH", "4"]
    assert "".join(chunks("PLEASANTHILLS")) == "PLEASANTHILLS"; assert max(map(len, chunks("PLEASANTHILLS"))) <= 3
@pytest.mark.parametrize("t,w", [("yes", True), ("Yeah, that's right", True), ("no", False), ("that's not right", False), ("okay", None), ("", None), ("uh", None)])
def test_yes_no(t, w): assert yes_no(t) is w
def test_readback_yes(): s = run(Capture(policy="readback"), "A B C 1", "yes"); assert (s.value, s.status) == ("ABC1", "confirmed")
@pytest.mark.parametrize("fix", ["no, it's P as in Peter", "no, P not T", "no, not T, P", "no, P A B"])
def test_readback_fix(fix):
    c = Capture(policy="readback"); s = run(c, "T A B", fix); assert not s.done and "P" in s.say
    s = c.on_answer("yes"); assert (s.value, s.status) == ("PAB", "confirmed")
def test_no_without_a_fix_asks_again_then_gives_up():
    c = Capture(policy="readback"); s = run(c, "T A B", "no"); assert s.expect == "value"
    s = c.on_answer("T A B"); s = c.on_answer("no"); assert s.status == "unresolved"
def test_length(): c = Capture(kind="digits", policy="length", length=10); assert run(c, "415 023 123").expect == "value"
def test_lookup(): assert run(Capture(policy="lookup", directory={"PAB"}), "P A B").status == "matched"
def test_lookup_near():
    c = Capture(policy="lookup", directory={"PAB", "XYZ"}); s = run(c, "T A B"); assert "P" in s.say and not s.done
def test_chunks_fix():
    c = Capture(policy="chunks"); s = run(c, "F M I T H", "no, S as in Sam", "yes", "yes"); assert (s.value, s.status) == ("SMITH", "confirmed")
def test_which():
    c = Capture(policy="doubt+readback"); c.start(); c.value = "FMITH"; c._queue = [(0, None)]; c._ask_next(); s = c.on_answer("S as in Sam"); assert c.value == "SMITH" and s.expect == "yesno"
def test_finished_value_cannot_change():
    c = Capture(policy="accept"); run(c, "A B")
    with pytest.raises(RuntimeError): c.on_answer("C")
def test_never_confirmed_without_a_yes():
    import random; r = random.Random(1); words = ["yes", "no", "okay", "", "S as in Sam", "no, T not P", "A B C", "five", "um", "no B"]
    for _ in range(3000):
        c = Capture(policy=r.choice(["readback", "chunks", "doubt+readback"])); s = c.start(); last = ("", "")
        for _ in range(30):
            a = r.choice(words); prev = s; s = c.on_answer(a)
            if s.done: break
        assert s.done
        if s.status == "confirmed": assert yes_no(a) is True and prev.expect == "yesno"

K = {"PATTERSON": 0.2, "SMITH": 1.0, "STODOLSKI": 0.001}
def test_list_asks_about_a_lost_double():
    c = Capture(kind="name", policy="doubt", known=K); s = run(c, "P A T E R S O N"); assert "or a double T" in s.say
    assert c.on_answer("It's there twice").value == "PATTERSON"
def test_list_never_changes_a_rare_name():
    c = Capture(kind="name", policy="doubt", known=K); s = run(c, "S T O D O L S K Y"); assert "Y as in yellow" in s.say and "I as in India" in s.say
    s = c.on_answer("Y as in yellow")
    while not s.done: s = c.on_answer({"S": "S as in Sam", "T": "T as in Tom", "D": "D as in David"}[c.value[c._at[0]]])
    assert s.value == "STODOLSKY"
@pytest.mark.parametrize("t,w", [("twice", True), ("double T", True), ("two", True), ("just one", False), ("once", False), ("T T", True), ("double T, to be sure", True), ("to single T", False), ("Why?", None), ("", None)])
def test_two(t, w): assert Capture._two(t, "T") is w

def test_answer_about_the_next_letter_changes_nothing():
    c = Capture(policy="doubt"); c.start(); c.value = "SMITH"; c._queue = [(0, None)]; c._ask_next(); assert c.on_answer("M as in Mary").value == "SMITH"
def test_a_third_letter_is_taken():
    c = Capture(policy="doubt"); c.start(); c.value = "DIM"; c._queue = [(0, None)]; c._ask_next(); assert c.on_answer("T as in Tom").value == "TIM"
def test_digits_never_hold_letters():
    s = run(Capture(kind="digits", policy="accept"), "four one O um two"); assert s.value == "4102"

def test_two_hearings_are_combined():
    from sayback.flow import fuse, Heard
    hs = [Heard(c, logp=-0.05, p_wrong=p) for c, p in zip("PHILLIPF", [.05, .01, .01, .01, .01, .01, .05, .3])]
    assert fuse(hs, "BHILLIPS") == "PHILLIPS"
    assert fuse([Heard(c, p_wrong=.05) for c in "PF"], "BS") == "BS"     # no confidence from the recogniser: trust the clearer second hearing
    assert fuse([Heard(c, p_wrong=.01) for c in "WOD"], "WOOD") == "WOOD"
    assert fuse([Heard(c, p_wrong=.02) for c in "CALE"], "VALE") == "VALE"
    assert fuse([Heard(c, p_wrong=.02) for c in "MARY"], "MARY") == "MARY"

@pytest.mark.parametrize("said,want", [("No, it's H is a hotel.", "H"), ("No, it sex is an X-ray.", "X"), ("No, it's E is an Edward.", "E")])
def test_a_garbled_fix_is_read_from_its_word(said, want):
    from sayback.flow import RIVALS
    assert Capture()._repair("Q" + (RIVALS.get(want) or RIVALS_OF.get(want)) + "Q", said) == "Q" + want + "Q"
RIVALS_OF = {}
def test_digit_answers_stay_digits():
    assert [Capture()._one(t, "4") for t in ("One.", "Zero.", "five")] == ["1", "0", "5"]

GARBLED = "He is in zoo. W is in water. S isn't snake."
def retry(**kw):
    c = Capture(policy="readback", **kw); run(c, "C W F", "no"); return c
def test_reader_letters_are_used_and_still_read_back():
    c = retry(); assert c.wants_reader(GARBLED) == GARBLED; s = c.on_answer(GARBLED, read="ZWS"); assert c.value == "ZWS" and s.expect == "yesno" and not s.done
@pytest.mark.parametrize("junk", ["", None, "THE CUSTOMER SAID ZWS", "Z"*12])
def test_implausible_reading_is_ignored(junk):
    a, b = retry(), retry(); assert a.on_answer(GARBLED, read=junk).say == b.on_answer(GARBLED).say
def test_reader_cannot_answer_other_questions():
    c = Capture(policy="readback"); c.start(); assert not c.wants_reader('A B C'); c.on_answer("A B C", read="XYZ"); assert c.value == "ABC"
    assert not c.wants_reader('uh') and not c.on_answer("uh", read="YES").done

def which(value, at=0, **kw):
    c = Capture(policy="doubt", **kw); c.start(); c.value = value; c._queue = [(at, None)]; c._ask_next(); return c
@pytest.mark.parametrize("said,held,want", [("He is in Tiger.", "TIM", "TIM"), ("He is in Tiger.", "PIM", "TIM"), ("It is in fish.", "SOX", "FOX"),
    ("S isn't snake.", "FAM", "SAM"), ("Ellis and Moore.", "LEE", "LEE"), ("He was in an art.", "UMA", "UMA"), ("As an ant.", "8B", "AB"), ("Eight.", "AB", "8B")])
def test_callers_own_word(said, held, want):     # speech-to-text lost the letter; only their word is left
    c = which(held); c.on_answer(said); assert c.value == want
def test_reader_for_one_letter():
    c = which("PIM"); q = c.wants_reader("He is in Tiger."); assert "Peter" in q and q.endswith("Tiger.")
    c.on_answer("He is in Tiger.", read="T"); assert c.value == "TIM"
    c = which("PIM"); c.on_answer("Hmm hm.", read="Q"); assert c.value == "PIM"        # not a letter that could be meant here
    c = which("PIM"); assert c.wants_reader("He is in Peter.") == ""                   # the offered word is there: no model needed
def test_a_correction_that_fits_several_letters_is_asked_about():
    c = Capture(kind="name", policy="readback"); s = run(c, "T I T T S", "No, it's P as in Peter"); assert "P as in Peter" in s.say and "letter" in s.say and s.expect == "which"
    s = c.on_answer("P as in Peter"); assert c.value.count("P") == 1 and s.expect == "yesno"
def test_a_bare_yes_is_not_a_value():
    c = Capture(policy="readback"); s = run(c, "Yes."); assert s.expect == "value" and c.value == ""
def test_random_calls_never_crash():
    import random; r = random.Random(7)
    words = ["yes", "no", "okay", "", "S as in Sam", "no, T not P", "A B C", "five", "um", "no B", "no, A B", "P I T T S B", "no, it's P as in Peter", "He is in tiger.", "twice", "no T I T T S B"]
    for _ in range(6000):
        c = Capture(kind=r.choice(["name", "code", "digits"]), policy=r.choice(["readback", "chunks", "doubt", "doubt+readback", "lookup+doubt"]), known=K, directory={"PITTSB"}, ask_above=r.choice([0, .08])); s = c.start()
        for _ in range(40):
            if s.done: break
            s = c.on_answer(r.choice(words))
        assert s.done

# ---- found by the outside review ----
@pytest.mark.parametrize("said", ["yes, it's P A B", "right, except the first letter is P", "yeah, almost, P as in Peter", "P as in Peter"])
def test_a_yes_with_a_correction_is_a_correction(said):
    c = Capture(policy="readback"); s = run(c, "T A B", said); assert not s.done and c.value == "PAB" and "P, A, B" in s.say
@pytest.mark.parametrize("said", ["is that right?", "all right let me spell it again", "right, but", "okay", "I see", "are you sure"])
def test_not_a_plain_yes(said):
    c = Capture(policy="readback"); s = run(c, "T A B", said); assert not s.done and c.value == "TAB"
@pytest.mark.parametrize("said", ["yes", "Yes, that's right.", "yep, perfect, thank you", "Yeah that's it", "yes that is correct"])
def test_plain_yes(said): assert run(Capture(policy="readback"), "T A B", said).status == "confirmed"
def test_the_rest_of_a_number_after_the_readback_started():
    c = Capture(kind="digits", policy="readback"); s = run(c, "four one five", "oh two three one two three four"); assert c.value == "4150231234" and not s.done
def test_chunks_reads_every_character_it_confirms():
    import random; r = random.Random(3); A = "BDF459MNT"
    for _ in range(4000):
        v = "".join(r.choice(A) for _ in range(r.randint(3, 9))); c = Capture(policy="chunks"); s = run(c, " ".join(v)); ok = {}
        for _ in range(30):
            if s.done or s.expect == "value": break
            k = c._part; heard_ = c._parts[k]
            a = "yes" if r.random() < .6 else "no, " + " ".join(r.choice(A) for _ in range(r.randint(1, 4)))
            if a == "yes": ok[k] = heard_
            s = c.on_answer(a)
        if s.status == "confirmed": assert "".join(ok[k] for k in sorted(ok)) == s.value
def test_a_fix_keeps_the_known_length():
    c = Capture(kind="digits", policy="readback", length=10); s = run(c, "4150231234", "no, four one five oh two three one two three"); assert not s.done and s.expect == "value"
def test_keypad():
    c = Capture(kind="digits", policy="keypad"); s = run(c, "four one"); assert s.expect == "keypad"; assert not c.on_keypad("").done
    c = Capture(kind="digits", policy="keypad"); run(c, "four one"); assert c.on_keypad("415").status == "typed"
@pytest.mark.parametrize("said", ["my phone number is four one five two two three", "hold on one second, it's four one five two two three", "It's for my son, 415 223"])
def test_talk_around_a_number_adds_no_digits(said):
    assert run(Capture(kind="digits", policy="accept"), said).value == "415223"
def test_talk_is_not_a_value():
    c = Capture(kind="name", policy="readback"); s = run(c, "what do you need"); assert s.expect == "value" and c.value == "" and not c._first
    assert run(Capture(kind="name", policy="accept"), "my name is Smith S M I T H").value == "SMITH"
@pytest.mark.parametrize("said,want", [("the first one", "BOY"), ("the second one", "DOY"), ("second", "DOY")])
def test_answer_by_position(said, want): c = which("BOY"); c.on_answer(said); assert c.value == want
def test_fix_by_position():
    c = Capture(kind="digits", policy="readback"); run(c, "4150231234", "no the last digit is nine"); assert c.value == "4150231239"
    c = Capture(kind="name", policy="readback"); run(c, "T A B", "no the first letter is P as in Peter"); assert c.value == "PAB"
# ---- second outside review ----
@pytest.mark.parametrize("said", ["yes, one", "yes, oh", "right?", "yes A", "No, that's right", "yes A B"])
def test_not_plain_enough_to_confirm(said):
    assert not run(Capture(kind="code", policy="readback"), "4 1 5 5", said).done
@pytest.mark.parametrize("said", ["uh-huh", "mhm", "that's it", "you got it", "absolutely", "yeah, perfect, thanks a lot", "yes for sure", "yes, no problem", "yep", "correct, thank you so much", "yeah it is", "Mm-hmm, yes.", "That’s right."])
def test_everyday_agreement(said): assert run(Capture(policy="readback"), "T A B", said).status == "confirmed"
def test_a_letter_lost_the_first_time_comes_back():
    c = Capture(kind="name", policy="readback"); s = run(c, "S M I T", "no", "S as in Sam, M as in Mary, I as in India, T as in Tom, H as in Henry"); assert c.value == "SMITH"
    c = Capture(kind="name", policy="readback"); s = run(c, "S M I T H", "no", "J as in John, O as in Oscar, N as in Nancy, E as in Edward, S as in Sam"); assert c.value == "JONES"
def test_a_refused_record_is_not_offered_again():
    c = Capture(kind="name", policy="lookup", directory={"BAKER"}); s = run(c, "M A K E R"); assert c.value == "BAKER"
    c.on_answer("no"); s = c.on_answer("M A K E R"); assert c.value == "MAKER" and not s.done
@pytest.mark.parametrize("said,want", [("Yeah, A B 1 2", "AB12"), ("Yes, S M I T H", "SMITH"), ("Okay S M I T H", "SMITH"), ("S M I T H thank you", "SMITH")])
def test_polite_words_are_not_letters(said, want): assert run(Capture(policy="accept"), said).value == want
def test_corrections_in_everyday_words():
    c = Capture(kind="digits", policy="readback"); run(c, "4150231234", "no the second to last digit is seven"); assert c.value == "4150231274"
    c = Capture(kind="digits", policy="readback"); run(c, "415555", "and 0198"); assert c.value == "4155550198"
    for said in ("there are two T's", "you missed an E at the end"):
        c = Capture(kind="name", policy="chunks"); run(c, "P A T", said); assert c.value == "PAT"

def test_ninety_answers_written_by_someone_who_never_saw_the_rules():
    import json, pathlib
    A = json.loads(pathlib.Path(__file__).with_name("caller_answers.json").read_text())
    assert not [t for t, w in A if w != "yes" and yes_no(t) is True]                 # never a yes that wasn't one
    assert sum(yes_no(t) is True for t, w in A if w == "yes") >= 28 and sum(yes_no(t) is False for t, w in A if w == "no") >= 29

def test_two_records_that_both_fit():
    c = Capture(kind="name", policy="lookup", directory={"BAKER", "FAKER", "SMITH"}); s = run(c, "M A K E R"); assert "B as in boy" in s.say and "F as in Florida" in s.say
    s = c.on_answer("F as in Florida"); assert (s.value, s.status) == ("FAKER", "matched")
    c = Capture(kind="name", policy="lookup", directory={"BAKER", "FAKER", "SMITH"}); run(c, "M A K E R"); s = c.on_answer("M as in Michael"); assert not s.done and c.value == "MAKER"      # someone else entirely

# ---- a second recogniser on the same audio ----
def _two(first, second, policy="second+ask", kind="name", answers=(), **kw):
    if "length" not in kw and kind != "name": kw["length"] = len(parse(first))
    kw.setdefault("known", {"SMITH": 1.0}); c = Capture(kind=kind, policy=policy, **kw); c.start(); s = c.on_answer(first, second=second); said = [s.say]
    for a in answers: s = c.on_answer(a); said.append(s.say)
    return c, s, said
def test_second_agrees_so_no_readback():
    for p in ("second", "second+ask"):
        _, s, _ = _two("S M I T H", "S. M. I. T. H.", p); assert (s.done, s.status, s.value) == (True, "agreed", "SMITH")
def test_second_all_reads_back_even_when_they_agree():
    _, s, _ = _two("S M I T H", "S M I T H", "second+all"); assert s.expect == "yesno"
def test_second_differs_by_one_letter_asks_about_that_letter_then_reads_back():
    _, s, said = _two("T A B", "P A B", answers=("P as in Peter", "yes")); assert "first letter" in said[0] and "Peter" in said[0] and "Texas" in said[0]
    assert "P, A, B" in said[1] and (s.value, s.status) == ("PAB", "confirmed")
def test_second_heard_a_double_letter():
    _, s, said = _two("W O D", "W O O D", answers=("twice", "yes")); assert "single O as in orange, or a double O" in said[0] and s.value == "WOOD"
    _, s, said = _two("W O D", "W O O D", answers=("Why?", "Double O.", "yes")); assert "single or double" in said[1] and s.value == "WOOD"        # "twice", as it is often written
    _, s, said = _two("W O D", "W O O D", answers=("Why?", "Wife.")); assert "I have W, O, D" in s.say                             # still unclear: keep the letter and read it back
def test_second_missing_empty_or_very_different_means_a_readback():
    for other in (None, "", "Hello there", "Q R S T U V W", "S M I", "S M I T H E R S"):
        c, s, _ = _two("S M I T H", other); assert s.expect == "yesno" and c.value == "SMITH", other
def test_second_never_agrees_on_nothing():
    _, s, _ = _two("", ""); assert not s.done and s.expect == "value"
def test_second_letter_o_is_a_zero_in_numbers():
    _, s, _ = _two("four one five", "4 1 5", kind="digits"); assert s.status == "agreed"
    _, s, _ = _two("four oh five", "4 O 5", kind="digits"); assert s.value == "405" and s.status == "agreed"
def test_second_does_not_outrank_the_known_length():
    _, s, _ = _two("four one five", "4 1 5", kind="digits", length=10); assert not s.done and s.expect == "value"
def test_second_repeat_uses_the_second_hearing_of_the_repeat():
    c, s, _ = _two("four one five", "4 1 9", kind="digits", policy="second", answers=("no",)); assert s.expect == "value"
    s = c.on_answer("four one nine", second="4 1 9"); assert s.expect == "yesno"                # after a refusal it always reads back
def test_second_agreeing_on_half_a_number_is_not_enough():
    for kw in (dict(kind="digits", length=None), dict(kind="code", length=None), dict(kind="name", known=None)):
        _, s, _ = _two("4 1 5" if kw["kind"] != "name" else "S M I", "4 1 5" if kw["kind"] != "name" else "S M I", **kw); assert s.expect == "yesno"
def test_second_dropped_letters_in_a_number_mean_a_readback():
    for a, b in (("four B five", "4 P 5"), ("four five", "4 B 5"), ("four A five two", "4 A 5 2")):
        c = Capture(kind="digits", length=3 if "two" in a else 2, policy="second+ask"); c.start(); s = c.on_answer(a, second=b); assert s.expect == "yesno", (a, b)
def test_second_hears_a_third_copy_so_once_or_twice_is_not_asked():
    _, s, _ = _two("two four two two nine", "2 4 2 2 2 9", kind="digits"); assert s.expect == "yesno"
def test_second_random_answers_never_crash_or_agree_wrongly():
    import random; r = random.Random(5)
    for _ in range(3000):
        a = "".join(r.choice("ABDEPT58O") for _ in range(r.randint(1, 7))); b = list(a)
        for _ in range(r.randint(0, 3)):
            i = r.randrange(len(b) + 1); b[i:i + r.randint(0, 1)] = r.choice("ABDEPT58O") if r.random() < .7 else ""
        c = Capture(kind="code", length=len(a), policy=r.choice(("second", "second+ask", "second+all"))); c.start(); s = c.on_answer(" ".join(a), second=" ".join(b)); n = 0
        if s.status == "agreed": assert parse(" ".join(a)) == parse(" ".join(b)) == s.value
        while not s.done and n < 30: s = c.on_answer(r.choice(("yes", "no", "P as in Peter", "twice", "once", "T as in tiger", "okay", "A B 5", " ".join(a))), second=" ".join(a)); n += 1
        assert s.done


def test_blurred_letters_can_be_read_back_with_a_word():
    from sayback.flow import BLURRED
    c = Capture(kind="code", policy="readback", read_words=BLURRED); c.start()
    assert "A, V as in Virginia, four, two" in c.on_answer("A V four two").say
    assert c.on_answer("Yes, V as in Virginia.").expect == "yesno" and c.value == "AV42"       # an echo changes nothing
    assert c.on_answer("Yes.").value == "AV42"
    d = Capture(kind="code", policy="readback"); d.start(); assert "as in" not in d.on_answer("A V four two").say
