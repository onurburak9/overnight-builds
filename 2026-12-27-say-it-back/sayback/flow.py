"""Say It Back: collect one spelled or dictated value with fixed rules. No model writes, changes or repeats a character.

    c = Capture(kind="code", policy="doubt+readback")
    step = c.start()                     # Step(say="...", expect="value")
    step = c.on_answer("R Q Z 8 4", ...)  # what speech-to-text wrote, plus tokens/times/log probabilities if it has them
    ... until step.done; then step.value and step.status ("confirmed", "matched", "accepted", "typed" or "unresolved")
"""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from .doubt import Heard, RIVALS, GROUPS, heard, score, weights
from .spoken import NATO, OOPS, REPEAT, TEENS, TENS, UNITS, _SKIP, chatter, cue_words, parse, _tokens

# The words the agent offers ("S as in Seattle"). Callers echo them, so they were picked for surviving a phone line and speech-to-text
# (evals/alphabet_check.py: 96 of 104 written correctly on voices not used to pick them, against 78 for the NATO alphabet).
WORDS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "apple boy Charlie delta Edward Florida Georgia hotel India Jennifer kangaroo "
             "London Michael November orange Peter queen Robert Seattle Texas umbrella Virginia William x-ray yellow zebra".split()))
DIGIT = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))
# Words people often use; the reply is matched to these even when speech-to-text garbles the letter itself.
COMMON = """apple boy charlie david edward frank george harry india john kite larry mary nancy oscar peter queen robert sam tom umbrella victor william yellow zebra
adam banana barbara bob cat chicago dog denver elephant eric florida golf georgia house henry ireland igloo jennifer jack kangaroo kevin lemon london
michael mexico november nevada orange oliver patrick pizza richard rabbit susan seattle thomas texas uncle vincent virginia washington walter yolanda""".split()
CUES = {**{w: w[0].upper() for w in COMMON}, **NATO, **{w.lower().replace("-", ""): c for c, w in WORDS.items()}}
YES = {"yes", "yeah", "yep", "yup", "correct", "right", "exactly", "sure", "perfect"}
NO = {"no", "nope", "nah", "wrong", "incorrect", "not", "isn't", "negative"}

RHYMES = "BCDEGPTVZ"                 # one vowel, told apart by a short burst that a phone line blurs
BLURRED = RHYMES + "FSMN"            # the letters worth a word in a read-back


# What may stand beside a yes. Anything else ("yes, it's P A B", "right, except the first letter") is content, so it isn't a plain yes.
_BESIDE_YES = set("""that that's it it's is this all okay ok thanks thank you great good perfect fine lovely sir ma'am please uh um ah mm hmm so well and
yes definitely indeed very much the number code name spelling cool alright dear go ahead me my""".split())
_AGREE = re.compile(r"\b(that's (it|the one)|that is it|you('ve)? got it|got it|absolutely|for sure|sounds good|uh[- ]?huh|mm[- ]?hmm|mhm)(?![\w'])")
_POLITE = re.compile(r"\b(no (problem|worries)|thanks a (lot|million|bunch))\b")
_NO_BUT_YES = re.compile(r"^\W*(?:no|nope),? (that's|it's|you're|that is|it is) (right|correct|fine|good|perfect)\W*$")


def yes_no(text: str) -> bool | None:
    """True for a plain yes, False for a clear no. "Okay", silence, a question, and a yes that comes with anything else are neither."""
    text = text.lower().replace("’", "'")
    if _NO_BUT_YES.match(text) or text.rstrip().endswith("?"): return False if text.split()[:1] in (["no"], ["no,"]) and not _NO_BUT_YES.match(text) else None
    tok = _tokens(_AGREE.sub("yes", _POLITE.sub(" ", re.sub(r"^\W*oh\b(?=.*\w)", " ", text))))[0]; w = set(tok)
    if w & NO or "that's not" in text.lower(): return False
    if w & YES and w <= YES | _BESIDE_YES and tok[0] not in ("is", "are", "was"): return True
    return None


def spell(value: str, words: str = "") -> str:
    """Text for the voice: digits as words, letters apart; a letter in words gets a word too, "V as in Virginia"."""
    return ", ".join(DIGIT[c] if c.isdigit() else f"{c} as in {WORDS[c]}" if c in words else c for c in value)


def chunks(value: str) -> list[str]:
    if value.isdigit() and len(value) == 10: return [value[:3], value[3:6], value[6:]]
    if value.isdigit() and len(value) == 7: return [value[:3], value[3:]]
    m = re.fullmatch(r"([A-Z]+)(\d+)", value)
    if m and len(value) > 4: return [c for part in m.groups() for c in _cut(part)]
    return _cut(value)


def _cut(s: str, n: int = 3) -> list[str]:
    if len(s) <= n + 1: return [s] if s else []
    k = -(-len(s) // n); q, r = divmod(len(s), k); out, i = [], 0
    for j in range(k): out.append(s[i:i + q + (j < r)]); i += q + (j < r)
    return out


def alike(a: str, b: str) -> bool:
    return a != b and (RIVALS.get(a) == b or RIVALS.get(b) == a or any(a in g and b in g for g in GROUPS.values()))


def fuse(first: list[Heard], second: str, rejected: bool = True) -> str:
    """Two hearings of one value: letters read out plainly, then again with a word for each. Their mistakes differ, so keep what agrees
    and, where they differ, take the second hearing only for a letter that sounds like it or that the first was unsure of.
    rejected: the caller has said the first hearing is wrong, so it can't be the answer unless nothing else fits."""
    a = "".join(h.char for h in first); n, m = len(a), len(second)
    D = [[max(i, j) if 0 in (i, j) else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1): D[i][j] = min(D[i-1][j-1] + (a[i-1] != second[j-1]), D[i-1][j] + 1, D[i][j-1] + 1)
    i, j, out, open_ = n, m, [], []
    while i or j:
        if i and j and D[i][j] == D[i-1][j-1] + (a[i-1] != second[j-1]):
            i -= 1; j -= 1; h, b = first[i], second[j]
            take = b != h.char and (h.p_wrong > 0.4 or alike(h.char, b) and (h.p_wrong > 0.1 or h.logp is None))
            if b != h.char and not take: open_.append((alike(h.char, b), h.p_wrong, len(out), b))
            out.append(b if take else h.char)
        elif i and D[i][j] == D[i-1][j] + 1: i -= 1; out.append(a[i])                 # the second hearing lost it
        else:
            j -= 1
            if rejected or (i and a[i-1] == second[j]) or (i < n and a[i] == second[j]): out.append(second[j])       # a letter the first one lost
    v = "".join(out[::-1])
    if rejected and m >= 3 and sum(x.size for x in SequenceMatcher(None, a, second, False).get_matching_blocks()) < 0.5 * max(n, m): return second     # nothing alike
    if v == a and rejected and open_:
        _, _, k, b = max(open_); out[k] = b; v = "".join(out[::-1])
    return v


@dataclass
class Step:
    say: str = ""
    expect: str = ""                 # value | yesno | which | keypad
    done: bool = False
    value: str = ""
    status: str = ""                 # confirmed (after a plain yes) | matched | agreed (two recognisers) | accepted | typed | unresolved


# "second...": another recogniser wrote down the same audio. Where the two agree on the first try, second and second+ask take
# the value and skip the read-back, but only a value known to be complete (the expected length, or a name on the common-name list), and
# never a code holding a letter that rhymes with B: both hear those wrong in the same way. Both recognisers
# hear the same pause, so they also agree on half a number. Where they differ, +ask asks about the letters they differ on and then reads back, and second reads back at once. second+all always reads back.
POLICIES = ("accept", "length", "readback", "chunks", "doubt", "doubt+readback", "lookup", "lookup+doubt", "keypad", "second", "second+ask", "second+all")


@dataclass
class Capture:
    kind: str = "code"               # name | digits | code
    policy: str = "doubt+readback"
    length: int | None = None        # expected number of characters, when the business knows it
    directory: set[str] | None = None          # records the value must match
    known: dict[str, float] | None = None      # common names -> how common; only decides what to ASK, never changes a letter
    system: str = "parakeet"         # whose doubt weights to use
    ask_above: float = 0.08          # ask about a character at least this likely to be wrong
    max_asks: int = 2                # doubtful characters asked about per value
    max_tries: int = 2               # full tries before giving up
    read_words: str = ""             # letters read back with a word, "V as in Virginia"; BLURRED is the set to try (evals/words_back.py). Off by default
    value: str = ""
    max_fixes: int = 4               # corrections taken before giving up
    tries: int = 0
    fixes: int = 0
    _mode: str = "value"
    _queue: list = field(default_factory=list)
    _read: str = ""
    _second: str | None = None
    _stray: bool = False
    question: str = ""
    _offered: str = ""
    _refused: set = field(default_factory=set)
    _kept: set = field(default_factory=set)
    _missed: set = field(default_factory=set)
    _then_read: bool = False
    _unclear: bool = False           # an answer about one letter that settled nothing
    _doubled: bool = False
    _first: list = field(default_factory=list)
    _doubts: list = field(default_factory=list)
    _at: tuple | None = None
    _part: int = 0
    _parts: list = field(default_factory=list)

    def __post_init__(self) -> None:
        def upper(d): return d if not d or next(iter(d)).isupper() else {k.upper(): d[k] for k in d} if isinstance(d, dict) else {k.upper() for k in d}
        if self.known and not isinstance(self.known, dict): self.known = dict.fromkeys(self.known, 1.0)      # a plain list of names will do
        self.known, self.directory = upper(self.known), upper(self.directory)

    # ---- public -----------------------------------------------------------------------------------------------------
    def start(self) -> Step:
        self._mode = "value"
        what = {"name": "spell your last name, letter by letter", "digits": "say the number, digit by digit", "code": "read me the code, one character at a time"}[self.kind]
        return Step(f"Please {what}.", "value")

    def wants_reader(self, text: str) -> str:
        """What to show a model that turns garbled words into letters, or "" when the rules are enough. Two cases: a value said again with a
        word per letter, and an answer about one letter that holds none of the words the agent offered."""
        if self._mode == "value" and self.tries > 0 and self.kind != "digits": return text
        if self._mode == "which" and self._at and self._at[1] != "double":
            old = self.value[self._at[0]]; pair = {old, self._at[1] or RIVALS.get(old)}
            words = {CUES[w] for w in _tokens(text)[0] if len(w) > 2 and w in CUES}
            if (old + (self._at[1] or RIVALS.get(old) or "")).isalpha() and not words & pair and yes_no(text) is None:
                return f"Question: {self.question}\nAnswer: {text}"
        return ""

    def on_answer(self, text: str, tokens=None, ts=None, lp=None, read: str | None = None, second: str | None = None) -> Step:
        """read: letters a model made of `text`. Used only when wants_reader(text), only if they are plausible. A re-spelled value is still
        checked against the first hearing; one letter must be one offered or one that sounds like it.
        second: what another recogniser wrote for the same audio, for the "second" policies. None (it failed or was late) means a read-back."""
        self._second = second
        read = re.sub(r"[^A-Z0-9]", "", (read or "").upper()) if self.wants_reader(text) else ""
        n = 1 if self._mode == "which" else self.length or len(self._first)
        self._read = read if read and (not n or abs(len(read) - n) <= (0 if self._mode == "which" else 2)) else ""
        return getattr(self, "_on_" + self._mode)(text, tokens, ts, lp)

    def on_keypad(self, digits: str) -> Step:
        self.value = re.sub(r"\D", "", digits)
        if self.length and len(self.value) != self.length: return self._again("I got {} digits".format(len(self.value)))
        if not self.value: return self._again("I didn't get any digits")
        return self._finish("typed")

    # ---- answers ----------------------------------------------------------------------------------------------------
    def _on_value(self, text, tokens, ts, lp) -> Step:
        if text and set(_tokens(text)[0]) <= YES | NO: return self._again("Sorry, I need the whole thing")          # a bare "yes" is not a value
        if self.kind != "digits" and not self._read and chatter(text): return self._again("Sorry, I need it spelled out")
        cued = self._read or cue_words(text, CUES, self.tries > 0) if self.kind != "digits" else None
        hs = [Heard(c, logp=0.0) for c in cued] if cued else heard(text, tokens, ts, lp, self.kind != "digits")
        if cued and self._first and abs(len(cued) - len(self._first)) <= 3:
            v = fuse(self._first, cued)
            if self.length and len(v) != self.length and len(cued) == self.length: v = cued      # only the second hearing has the right length
            hs = [Heard(c, logp=0.0) for c in v]
        elif not cued:
            self._first = score(heard(text, tokens, ts, lp), weights().get(self.system)) if self.kind != "digits" else []
        if self.kind == "digits":                                    # "oh" may come back as the letter O; anything else isn't a digit
            for h in hs: h.char = "0" if h.char == "O" else h.char
            self._stray = any(not h.char.isdigit() for h in hs)      # "four B five": dropped, but not something to be sure about
            hs = [h for h in hs if h.char.isdigit()]
            if self.length == 10 and len(hs) == 11 and hs[0].char == "1": hs = hs[1:]      # "one, four one five ...": the country code
        self.value = "".join(h.char for h in hs); self._doubts = []; self._unclear = False
        if not self.value: return self._again("Sorry, I didn't catch that")
        p = self.policy
        if p == "accept": return self._finish("accepted")
        if self.length and len(self.value) != self.length:
            return self._again(f"I heard {len(self.value)} characters and expected {self.length}")
        if p == "length": return self._finish("accepted")
        if p == "keypad" and self.kind == "digits": self._mode = "keypad"; return Step("Please type it on your keypad.", "keypad")
        if "lookup" in p:
            if self.value in (self.directory or ()): return self._finish("matched")
            near = self._nearest()
            two = self._two_records()
            if two: self.value, i, other = two; self._queue = [(i, other)]; return self._ask_next()
            if near and p == "lookup": self.value = self._offered = near; return self._readback()
        if p.startswith("second"):
            other = self._other_value()
            if other == self.value and not self._stray and p != "second+all" and self.tries == 0 and self._complete() and self._plain(text, second=self._second): return self._finish("agreed")
            if p != "second" and other and not cued:
                self._queue = self._differences(other)
                if self._queue: self._then_read = True; return self._ask_next()
            return self._readback()
        if "doubt" in p:
            score(hs, weights().get(self.system) or next(iter(weights().values())))
            self._doubts = [] if cued else [i for _, i in sorted(((h.p_wrong, i) for i, h in enumerate(hs)), reverse=True)]
            hint = self._hint()
            d = [(h.p_wrong, i) for i, h in enumerate(hs) if h.p_wrong >= self.ask_above and not (hint and hint[0] == i)]
            q = ([hint] if hint else []) + [(i, None) for _, i in sorted(d, reverse=True)]
            self._queue = sorted(q[:self.max_asks], key=lambda x: x[0])
            self._doubts = [i for i in self._doubts if i not in {k for k, _ in self._queue}]
            if self._queue: return self._ask_next()
            return self._after_doubt()
        if p == "chunks": self._part = 0; self._parts = chunks(self.value); return self._readback_part()
        return self._readback()

    def _on_which(self, text, *_) -> Step:
        i, alt = self._at; old = self.value[i]
        if alt == "double":
            two = self._two(text, old)
            if two is None and not self._doubled: self._doubled = True; return Step("Sorry, single or double?", "which")        # never take a garbled answer for a no
            if two:
                self.value = self.value[:i] + old + self.value[i:]
                self._queue = [(k + (k > i), a) for k, a in self._queue]
                self._doubts = [k + (k > i) for k in self._doubts]
        else:
            offered = {old, alt or RIVALS.get(old)}
            got = self._read if self._read and (self._read in offered or alike(self._read, old)) else self._one(text, old, alt)
            if got and got not in offered and got in (self.value[max(0, i - 1):i] + self.value[i + 1:i + 2]):
                got = None                                            # they answered about the letter next door: leave this one alone
            self._unclear |= got is None
            if got: self.value = self.value[:i] + got + self.value[i + 1:]
            if got == old: self._kept.add((i, self.value)); self._missed.add((self.tries, alt))
        return self._ask_next() if self._queue else self._after_doubt()

    def _on_yesno(self, text, *_) -> Step:
        yn = yes_no(text)
        if yn is True: return self._finish("confirmed")
        if yn is False and self._offered == self.value: self._refused.add(self.value)      # don't offer that record again
        fixed = self._repair(self.value, text) or self._rest(text) if yn is False or self._content(text) else None
        if fixed and yn is None and len(fixed) == len(self.value) and sum(a != b for a, b in zip(fixed, self.value)) == 1 and set(fixed) <= set(self.value):
            fixed = None                                              # "V as in Virginia" when there is a V already: an echo, not a second V
        if fixed and fixed != self.value:
            self.fixes += 1
            if self.fixes > self.max_fixes: return self._finish("unresolved")
            if self.length and len(fixed) != self.length: return self._again(f"That makes {len(fixed)} characters and I expected {self.length}")
            self.value = fixed; self._doubts = []; return self._readback("Thanks. ")
        spot = self._which_spot(self.value, text, yn is False)
        if spot and (self.tries, spot[1]) not in self._missed:         # one wrong guess about where that letter goes is enough; then the whole thing again
            self.fixes += 1
            if self.fixes > self.max_fixes: return self._finish("unresolved")
            self._doubts = []; self._queue = [spot]; self._then_read = True; return self._ask_next()
        if yn is None and not getattr(self, "_reasked", False): self._reasked = True; return Step("Is that right, yes or no?", "yesno")
        self._reasked = False
        if self._doubts and self.policy == "doubt+readback":
            self._queue = sorted((i, None) for i in self._doubts[:2]); self._doubts = []
            return self._ask_next()
        return self._again("Okay, let's do it once more")

    def _on_part(self, text, *_) -> Step:
        parts = self._parts; yn = yes_no(text)                        # never cut again: every part must be read out as it now stands
        if yn is True:
            self._part += 1
            return self._finish("confirmed") if self._part >= len(parts) else self._readback_part()
        fixed = self._repair(parts[self._part], text) if yn is False or self._content(text) else None
        if fixed is None and yn is None and not getattr(self, "_reasked", False): self._reasked = True; return Step("Is that part right, yes or no?", "yesno")
        self._reasked = False
        if fixed is None: return self._again("Okay, let's do it once more")
        self.fixes += 1
        if self.fixes > self.max_fixes: return self._finish("unresolved")
        parts[self._part] = fixed; self.value = "".join(parts)
        if self.length and len(self.value) != self.length: return self._again(f"That makes {len(self.value)} characters and I expected {self.length}")
        return self._readback_part("Thanks. ")

    def _other_value(self) -> str:
        """The second recogniser's value, by the same rules."""
        if not self._second: return ""
        cued = cue_words(self._second, CUES, self.tries > 0) if self.kind != "digits" else None
        v = cued or parse(self._second, self.kind != "digits")
        if self.kind == "digits": v = v.replace("O", "0"); self._stray |= any(not c.isdigit() for c in v); v = "".join(c for c in v if c.isdigit()); v = v[1:] if self.length == 10 and len(v) == 11 and v[0] == "1" else v
        return v

    def _plain(self, text: str, second: str) -> bool:
        """Said straight through? A number put right halfway or with its area code last, or a name said but not spelled, is read back."""
        if self.kind == "name": return any(len(re.findall(r"\b[a-z]\b", t.lower())) >= 2 or cue_words(t, CUES) for t in (text, second))
        return not any((OOPS | {"mean", "wait", "instead"}) & set(_tokens(t)[0]) or parse(t.lower().partition("area code")[0] if "area code" in t.lower() else "", False) for t in (text, second))

    def _complete(self) -> bool:
        """May two recognisers that agree be believed? Never on half a value, and not on a letter that rhymes with B outside the name list: on a
        phone line both hear V as B or D, so 5 of the 53 such codes they agreed on were wrong (0 of 21 without one, 0 of 256 numbers)."""
        if self.kind == "name" and self.value in (self.known or ()): return not self.length or len(self.value) == self.length
        return len(self.value) == self.length and not set(self.value) & set("BCDEGPTVZ") if self.length else False

    def _differences(self, other: str) -> list:
        """Where the two recognisers differ, as questions: (position, the other's letter) or (position, "double"). Empty when they differ in
        more places than may be asked about, or in a way one question can't settle (a letter only one of them heard)."""
        out = []
        for op, i1, i2, j1, j2 in SequenceMatcher(None, self.value, other, False).get_opcodes():
            if op == "equal": continue
            if op == "replace" and i2 - i1 == j2 - j1: out += [(i1 + k, other[j1 + k]) for k in range(i2 - i1)]
            elif op == "insert" and j2 - j1 == 1 and other[j1] in (self.value[i1 - 1:i1] if i1 else "", self.value[i1:i1 + 1]):
                k = i1 if self.value[i1:i1 + 1] == other[j1] else i1 - 1
                if other[j1] in self.value[max(0, k - 1):k] + self.value[k + 1:k + 2]: return []       # already there twice: "single or double?" would mislead
                out.append((k, "double"))
            else: return []
        return out if len(out) <= self.max_asks else []

    # ---- steps ------------------------------------------------------------------------------------------------------
    def _ask_next(self) -> Step:
        self._doubled = False; self._at = self._queue.pop(0); i, alt = self._at; c = self.value[i]; self._mode = "which"
        n = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]
        where = f"the {n[i]} {'letter' if c.isalpha() else 'digit' if self.kind == 'digits' else 'character'}" if i < 10 else f"character {i + 1}"
        self.question = ""
        if alt == "double": return Step(f"Is {where} a single {self._cue(c)}, or a double {DIGIT.get(c, c)}?", "which")
        r = alt or RIVALS.get(c)
        if r: self.question = f"Was {where} {self._cue(c)}, or {self._cue(r)}?"; return Step(self.question, "which")
        return Step(f"What was {where}? A word for it helps, like S as in Seattle.", "which")

    def _hint(self) -> tuple[int, str] | None:
        """Where a much more common name differs from what was heard: (position, other letter) or (position, "double")."""
        v = self.value
        if self.kind != "name" or not self.known or v in self.known: return None
        best = (0.0, None)
        for i, c in enumerate(v):
            for r in {x for g in GROUPS.values() if c in g for x in g if x != c and x.isalpha()}:
                p = self.known.get(v[:i] + r + v[i + 1:], 0) * (4 if RIVALS.get(r) == c or RIVALS.get(c) == r else 1)
                if p > best[0]: best = (p, (i, r))
            p = self.known.get(v[:i] + c + v[i:], 0)
            if p > best[0]: best = (p, (i, "double"))
        return best[1]

    @staticmethod
    def _two(text: str, c: str) -> bool | None:
        """Double (True), single (False) or not clear. Speech-to-text turns a bare "twice" into "why?" or "wife" half the time (evals/once_twice.py)."""
        t = " ".join(_tokens(text)[0])
        t = re.sub(r"\b(?:not|isn't|no)(?: an?)? (?:double|doubled|twice)\b", "single", t)
        if re.search(r"\b(single|once|just one)\b", t) and not re.search(r"\bnot(?: an?)? (single|once|just one)\b", t): return False
        if re.search(r"\b(double|doubled|twice)\b", t): return True
        if re.search(r"\b(single|once|just one)\b", t): return False
        if re.search(r"\b(two|both|to|too)\b", t) or parse(text, False).count(c) >= 2: return True
        return False if re.search(r"\b(one|only)\b", t) else None

    def _after_doubt(self) -> Step:
        if "lookup" in self.policy:
            if self.value in (self.directory or ()) and not self._unclear: return self._finish("matched")
            near = self._nearest() if self.value not in (self.directory or ()) else None
            if near: self.value = self._offered = near
            return self._readback()
        back, self._then_read = self._then_read, False
        return self._readback() if back or self.policy == "doubt+readback" else self._finish("accepted")

    @staticmethod
    def _cue(c: str) -> str: return DIGIT[c] if c.isdigit() else f"{c} as in {WORDS[c]}"

    def _readback(self, lead: str = "") -> Step:
        self._mode = "yesno"; self._reasked = False
        return Step(f"{lead}I have {'; '.join(spell(c, self.read_words) for c in chunks(self.value))}. Is that right?", "yesno")

    def _readback_part(self, lead: str = "") -> Step:
        self._mode = "part"
        return Step(f"{lead}{spell(self._parts[self._part], self.read_words)}?", "yesno")

    def _again(self, why: str) -> Step:
        self.tries += 1
        if self.tries >= self.max_tries: return self._finish("unresolved")
        self._mode = "value"
        how = "with a word for each letter, like S as in Seattle" if self.kind != "digits" else "one digit at a time"
        return Step(f"{why}. Please say it again, {how}.", "value")

    def _finish(self, status: str) -> Step:
        self._mode = "over"
        return Step("", "", True, self.value, status)

    def _on_over(self, *_) -> Step:
        raise RuntimeError("this value is already finished")

    # ---- understanding a fix ----------------------------------------------------------------------------------------
    def _one(self, text: str, old: str, alt: str | None = None) -> str | None:
        """The single character meant by the answer to "S as in Seattle, or F as in Florida?", or None when it isn't clear (keep the letter).
        Speech-to-text loses the letter and garbles the sentence ("He is in tiger."), so the example word decides: a word it knows, a word that
        sounds like one, or else the first letter of the caller's own word if that letter could be meant here."""
        r = alt or RIVALS.get(old); tok = _tokens(text)[0]
        if r and set(tok) <= {"the", "it", "it's", "was", "is", "one", "yes", "first", "second", "former", "latter"}:     # "the second one"
            if {"first", "former"} & set(tok): return old
            if {"second", "latter"} & set(tok): return r
        if not (old.isalpha() or (r or "").isalpha()):
            if yes_no(text) is True: return old
            s = parse(re.sub(r"(?i)\bnot(?: an?)? \w+", " ", text), keep_words=False); return s[-1] if s else None      # "five, not nine" is five
        if "8" in (old, r) and {"eight", "8"} & set(tok): return "8"
        known = [CUES[w] for w in tok if len(w) > 2 and w in CUES]
        for c in known:
            if c in (old, r): return c
        long = [w for w in tok if len(w) > 2 and w not in _SKIP and w not in YES | NO]
        first = long[-1][0].upper() if long and (len(tok) > 1) else None         # their own word: "isn't snake", "is in tiger"
        if known and not (first in (old, r) and tok[-1] not in CUES): return known[-1]
        near = self._cue_like(text, [old, r]) if r else None
        if near and not (first in (old, r) and self._cue_like(text, [old, r], 0.75) is None): return near
        if first and (first in (old, r) or alike(first, old)): return first
        near = self._cue_like(text)
        if near and (near in (old, r) or alike(near, old)): return near
        if yes_no(text) is True: return old
        if len(tok) > 1: text = re.sub(r"\b(and|an|in|is|as|a|he|she|was)\b", " ", text.lower())
        s = parse(re.sub(r"\b(no|yes|it's|its|the|was|first|second|one)\b(?=.*\w)", " ", text.lower()), keep_words=False)
        return s if len(s) == 1 else None

    @staticmethod
    def _cue_like(text: str, options=None, least: float = 0.6) -> str | None:
        """The cue word this sounds most like ("Eggward" -> E as in Edward), when one is clearly closest."""
        tok = [w for w in _tokens(text)[0] if len(w) > 2]
        tails = {w for w in tok} | {a + b for a, b in zip(tok, tok[1:])}
        best = sorted(((max((SequenceMatcher(None, w, WORDS[c].lower()).ratio() for w in tails), default=0), c)
                       for c in (options or WORDS) if c.isalpha()), reverse=True)
        if not best or best[0][0] < least or (len(best) > 1 and best[0][0] - best[1][0] < 0.12): return None
        return best[0][1]

    def _repair(self, part: str, text: str) -> str | None:
        """"No, it's P as in Peter" -> put P where the closest-sounding character stands. None when it isn't clear."""
        t = re.sub(r"\b(no+|nope|wrong|yes|yeah|yep|right|correct|exactly|almost|but|except|it's|its|it is|that's|should be|sorry|the|is)\b", " ", re.sub(r"\b(it's|its|is|that's|was|be) an? (?=[a-z]\b)", r"\1 ", text.lower()))
        back = re.search(r"\b(second|third|next) (?:to|from the) last\b(?:\s+(?:letter|digit|number|one|character))*", t)
        if back: t = t[:back.start()] + " last " + t[back.end():]
        at = re.search(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|ends|starts)\b(?:\s+(?:letter|digit|number|one|character|with|in))*", t)
        if at:                                                       # "the last digit is nine"
            k = {"last": len(part) - 1, "ends": len(part) - 1, "starts": 0}.get(at[1], ("first second third fourth fifth sixth seventh eighth ninth tenth".split() + [at[1]]).index(at[1]))
            if back: k = len(part) - (3 if back[1] == "third" else 2)
            rest = t[at.end():]; named = [CUES[w] for w in _tokens(rest)[0] if len(w) > 2 and w in CUES]
            c = named[0] if named else parse(rest, False)
            return part[:k] + c + part[k + 1:] if len(c) == 1 and 0 <= k < len(part) else None
        m = re.search(r"(.*?)\bnot\b(.*)", t)                         # "F, not S" / "not S, F"
        if m:
            a, b = parse(m[1], False), parse(m[2], False)
            if len(a) == 1 and b and part.count(b[0]) == 1: return part.replace(b[0], a)
            if not a and len(b) == 2 and part.count(b[0]) == 1: return part.replace(b[0], b[1])
            return None
        named = {CUES[w] for w in _tokens(t)[0] if len(w) > 2 and w in CUES}
        s = named.pop() if len(named) == 1 else parse(t, keep_words=False)       # "it's H is a hotel": the word says which letter
        if len(s) <= 1 and re.search(r"\b(as|is|in|and|an)\b", text.lower()) and not re.search(r"\bas in\b", t):
            s = self._cue_like(t) or s
        if self.kind == "digits": s = "".join("0" if c == "O" else c for c in s if c.isdigit() or c == "O")
        talk = [w for w in _tokens(t)[0] if len(w) > 1 and not w.isdigit() and w not in UNITS and w not in TEENS and w not in TENS and w not in REPEAT and w not in CUES and w not in ("as", "in", "and", "for", "like", "oh", "uh", "um", "not", "hundred", "thousand")]
        if not s or len(s) > 1 and len(talk) >= 2: return None       # "you missed an E at the end" isn't three letters
        if len(s) == 1:
            at = [i for i, c in enumerate(part) if RIVALS.get(c) == s or RIVALS.get(s) == c] or [i for i, c in enumerate(part) if alike(c, s)]
            return part[:at[0]] + s + part[at[0] + 1:] if len(at) == 1 else None
        if abs(len(s) - len(part)) <= 1: return s                     # the caller said the whole part again
        return None

    @staticmethod
    def _content(text: str) -> bool:
        """Does an answer that is neither yes nor no hold characters ("P as in Peter"), and not just talk ("okay", "I see")?"""
        tok = [w for w in _tokens(text)[0] if w not in {"i", "a", "see", "ok", "okay", "you", "are", "be", "one", "oh", "and", "in", "an"}]
        return any(len(w) == 1 or w.isdigit() or w in UNITS or w in CUES for w in tok)

    def _rest(self, text: str) -> str | None:
        """More of the value, said after the read-back had started ("four one five" ... "oh two three"). Only for digits and codes, and only
        when the answer is nothing but characters; the whole is read back again."""
        tok = _tokens(text)[0]
        if self.kind == "name" or not tok or not all(len(w) == 1 or w.isdigit() or w in UNITS or w in TEENS or w in TENS or w in REPEAT or w in ("uh", "um", "and") for w in tok): return None
        more = parse(re.sub(r"(?i)\band\b", " ", text), False)
        if self.kind == "digits": more = "".join("0" if c == "O" else c for c in more if c.isdigit() or c == "O")
        if len(more) < 2: return None
        over = yes_no(text) is False or len(more) >= len(self.value) and sum(x == y for x, y in zip(more[:3], self.value)) >= 2     # from the top again
        return more if over else self.value + more

    def _which_spot(self, part: str, text: str, no: bool = True) -> tuple[int, str] | None:
        """"No, it's P as in Peter" when several letters could have been that P: the likeliest one, to ask about.
        no=False: speech-to-text lost the "no" ("Noah's P is in Peter"). Then only a letter the value doesn't have is news; one it has may be a yes."""
        named = {CUES[w] for w in _tokens(text)[0] if len(w) > 2 and w in CUES and w not in YES | NO}
        if not named:                                                # "P is in P here": the word is lost, the letter came through twice
            m = re.search(r"\b([a-z]) (?:is|as) (?:in|an) \1", text.lower()); named = {m[1].upper()} if m else named
        if len(named) != 1 or not no and named <= set(part): return None
        s = named.pop(); at = [i for i, c in enumerate(part) if RIVALS.get(c) == s or RIVALS.get(s) == c] or [i for i, c in enumerate(part) if alike(c, s)]
        at = [i for i in at if (i, part) not in self._kept]            # already asked about, and the caller kept it
        if not at: return None
        doubt = {i: h.p_wrong for i, h in enumerate(self._first)} if len(self._first) == len(part) else {}
        return max(at, key=lambda i: doubt.get(i, 0)), s

    def _two_records(self) -> tuple[str, int, str] | None:
        """Two records that fit equally well and differ from what was heard in the same place: ask which ("B as in boy, or F as in Florida?")."""
        H = sorted(h for h in self._near_records() if len(h) == len(self.value))
        if len(H) != 2: return None
        d = [i for i, (a, b) in enumerate(zip(*H)) if a != b]
        return (H[0], d[0], H[1][d[0]]) if len(d) == 1 else None

    def _nearest(self) -> str | None:
        """The one directory entry that differs by one changed or one lost character, if there is exactly one."""
        hits = self._near_records(); return hits.pop() if len(hits) == 1 else None

    def _near_records(self) -> set[str]:
        v, hits = self.value, set()
        for i, c in enumerate(v):
            for r in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
                if r != c and (cand := v[:i] + r + v[i + 1:]) in (self.directory or ()): hits.add(cand)
                if (cand := v[:i] + r + v[i:]) in (self.directory or ()): hits.add(cand)
        return hits - self._refused
