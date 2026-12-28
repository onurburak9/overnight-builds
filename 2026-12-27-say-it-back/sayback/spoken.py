"""Turn a speech-to-text transcript of a spelled or dictated code into characters.

`parse("m as in mary, double five, oh")` -> "M550". Pure text rules: no model, no guessing at what was meant.
"""
from __future__ import annotations
import re

UNITS = {"zero": "0", "oh": "0", "o'": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
         "six": "6", "seven": "7", "eight": "8", "nine": "9", "niner": "9"}
TEENS = {"ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15",
         "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19"}
TENS = {"twenty": "2", "thirty": "3", "forty": "4", "fifty": "5", "sixty": "6", "seventy": "7", "eighty": "8",
        "ninety": "9"}
NATO = {w: w[0].upper() for w in ("alpha alfa bravo charlie delta echo foxtrot golf hotel india juliet juliett kilo lima mike "
        "november oscar papa quebec romeo sierra tango uniform victor whiskey whisky xray yankee zulu").split()}
# How speech-to-text writes a letter name when it does not write the letter.
LETTER_WORDS = {"ay": "A", "bee": "B", "be": "B", "cee": "C", "see": "C", "sea": "C", "dee": "D", "ee": "E", "ef": "F", "eff": "F",
                "gee": "G", "aitch": "H", "eye": "I", "jay": "J", "kay": "K", "okay": "OK", "ok": "OK", "el": "L", "ell": "L",
                "em": "M", "en": "N", "and": "N", "an": "N", "pee": "P", "cue": "Q", "queue": "Q", "are": "R", "ar": "R", "ess": "S",
                "tee": "T", "tea": "T", "you": "U", "yew": "U", "vee": "V", "ex": "X", "why": "Y", "wye": "Y", "zee": "Z",
                "zed": "Z", "double-u": "W"}
# Homophones that are digits when a code is expected.
DIGIT_WORDS = {"to": "2", "too": "2", "for": "4", "fore": "4", "won": "1", "ate": "8", "sex": "6", "tree": "3", "fife": "5"}
FILLER = {"uh", "um", "er", "is", "it", "its", "my", "number", "code", "letter", "area", "then", "dash", "hyphen", "space", "a's",
          "apostrophe", "capital", "uppercase", "period", "wait", "that", "that's", "spelled", "again", "name", "last", "surname"}
# "seven, no, sorry, nine": what follows replaces what came before.
OOPS = {"no", "sorry", "nope", "actually", "correction", "oops", "scratch"}
REPEAT = {"double": 2, "triple": 3}


def _tokens(text: str) -> tuple[list[str], list[tuple[int, int]]]:
    tok, span = [], []
    for m in re.finditer(r"[a-z]+(?:'[a-z]+)?|\d+", text.lower().replace("’", "'")):
        w = m[0][:-2] if m[0].endswith("'s") else m[0]
        if w == "ray" and tok and tok[-1] == "x": tok[-1], span[-1] = "xray", (span[-1][0], m.end()); continue
        if w in ("u", "you") and tok and tok[-1] == "double": tok[-1], span[-1] = "w", (span[-1][0], m.end()); continue
        tok.append(w); span.append((m.start(), m.end()))
    return tok, span


def _value(w: str) -> int | None:
    """0-99 for a number word, else None ("oh" is a digit, not a quantity)."""
    for table in (UNITS, TEENS, TENS):
        if w in table and w not in ("oh", "o'", "zero", "niner"):
            return int(table[w]) * (10 if table is TENS else 1)
    return None


def _quantity(tok: list[str], i: int) -> tuple[str, int] | None:
    """"seven thousand one hundred and eighty six" -> ("7186", tokens used). Needs a hundred or thousand; otherwise
    "nineteen fifty" stays two groups, 19 and 50."""
    def below_100(j):
        v = _value(tok[j]) if j < len(tok) else None
        if v is None: return None, j
        if v >= 20 and j + 1 < len(tok) and tok[j + 1] in UNITS and _value(tok[j + 1]):
            return v + _value(tok[j + 1]), j + 2
        return v, j + 1
    def below_1000(j):
        v, k = below_100(j)
        if v is None or k >= len(tok) or tok[k] != "hundred": return v, k, False
        k += 1; k2 = k + 1 if k < len(tok) and tok[k] == "and" else k
        r, k3 = below_100(k2)
        if r is not None and k2 == k and r < 10 and k3 < len(tok) and _value(tok[k3]) is not None: r = None    # "eight hundred, five five five"
        return (v * 100, k, True) if r is None else (v * 100 + r, k3, True)
    v, j, big = below_1000(i)
    if v is None: return None
    if j < len(tok) and tok[j] == "thousand":
        j += 1; k = j + 1 if j < len(tok) and tok[j] == "and" else j
        r, k2, _ = below_1000(k)
        return (str(v * 1000), j - i) if r is None else (str(v * 1000 + r), k2 - i)
    return (str(v), j - i) if big else None


def _spans(text: str, keep_words: bool = True) -> list[tuple[str, int, int]]:
    (tok, span), out, i, times = _tokens(text), [], 0, 1

    def put(s: str, used: int = 1) -> None:
        nonlocal times, i
        a, b = span[i][0], span[i + used - 1][1]
        exact = used == 1 and len(s) == b - a and s.lower() == text[a:b].lower()     # letters or digits written as such
        for k, c in enumerate(s):
            where = (a + k, a + k + 1) if exact else (a, b)
            out.extend([(c, *where)] * (times if k == 0 else 1))
        times = 1
        i += used

    while i < len(tok):
        w = tok[i]
        nxt = tok[i + 1] if i + 1 < len(tok) else ""
        q = _quantity(tok, i)
        if q:
            put(*q)
        elif w in REPEAT and nxt:
            times = REPEAT[w]; i += 1
        elif tok[i + 1:i + 3] == ["as", "in"] and i + 3 < len(tok):   # "b as in boy": trust the example word
            put(tok[i + 3][0].upper(), 4)
        elif nxt == "for" and len(w) == 1 and w.isalpha() and i + 2 < len(tok) and tok[i + 2][0] == w and len(tok[i + 2]) > 2:
            put(w.upper(), 3)                                          # "b for boy"
        elif w.isdigit() or (len(w) == 1 and w.isalpha()):
            put(w.upper())
        elif w in UNITS:
            put(UNITS[w])
        elif w in TEENS:
            put(TEENS[w])
        elif w in TENS:
            if nxt in UNITS and UNITS[nxt] != "0": put(TENS[w] + UNITS[nxt], 2)
            else: put(TENS[w] + "0")
        elif w == "the":                       # "The RAVK" for D R A V K: a lone "the" before spelled letters is a D
            if not out and nxt and nxt not in ("number", "code", "letter", "name", "area", "last", "first"): put("D")
            else: i += 1
        elif w in NATO:
            put(NATO[w])
        elif w in LETTER_WORDS:
            put(LETTER_WORDS[w])
        elif w in DIGIT_WORDS:                 # "for", "to": digits only beside a digit or a letter, not in "it's for my son"
            if keep_words or any(_code_like(x) for x in (tok[i - 1] if i else "", nxt)): put(DIGIT_WORDS[w])
            else: i += 1
        elif w not in FILLER and keep_words:
            put(re.sub(r"[^a-z]", "", w).upper())
        else:
            i += 1
    for k in range(1, len(out) - 1):           # a letter O between two digits is a zero
        if out[k][0] == "O" and out[k - 1][0].isdigit() and out[k + 1][0].isdigit(): out[k] = ("0", *out[k][1:])
    return out


def parse_spans(text: str, keep_words: bool = True) -> list[tuple[str, int, int]]:
    """[(character, start, end)]: each character heard, with the slice of the transcript it came from."""
    text = re.sub(r"(?i)\b(one|a|just a|give me a|two) (second|sec|moment|minute)s?\b", lambda m: " " * len(m[0]), text)
    if len(re.findall(r"\b(?:[A-Za-z]|\d+)\b", text)) >= 2 or re.search(r"[A-Za-z]-[A-Za-z]-", text):          # polite words around something spelled
        text = re.sub(r"(?i)^\W*(?:(?:yes|yeah|yep|okay|sure|alright|hi|hello|well)\b[\s,.]*)+", lambda m: " " * len(m[0]), text)
        text = re.sub(r"(?i)\b(?:thank you|thanks|please|that's it|that's all)[\s,.!]*$", lambda m: " " * len(m[0]), text)
    parts, at = [], 0
    for m in re.finditer(r"(?i)\b(?:(?:%s|i mean|wait|that|it's)\b[\s,.]*)*\b(?:%s|i mean)\b(?:[\s,.]*(?:%s|wait|that|i mean)\b)*" % (("|".join(OOPS),) * 3), text):
        parts.append((text[at:m.start()], at)); at = m.end()
    parts.append((text[at:], at)); out = []
    for part, at in parts:
        now = [(c, a + at, b + at) for c, a, b in _spans(_name_then_letters(part), keep_words)]
        out = _corrected(out, now) if out and now else out or now
    return out


def _corrected(old: list, new: list) -> list:
    """The caller corrected themselves. As long as before: they started over. Otherwise the new part replaces the last stretch that starts
    the same way ("eight four, sorry, eight five"), or just the last character ("seven, no, nine")."""
    if len(new) >= len(old): return new
    k = next((i for i in range(1, min(4, len(old)) + 1) if old[-i][0] == new[0][0]), 1)
    return old[:-k] + new


def _name_then_letters(text: str) -> str:
    """"Garcia. That's G A R C I A": blank out the name said first (same length, so positions still fit)."""
    m = re.match(r"(?i)\s*(?:(?:my|the|last|first|name|surname|is|it's)\s+)*([A-Za-z]{3,})[\s,.]+(?:(?:that's|it's|spelled)[\s,.:]+)?(?=([A-Za-z])(?:[\s.,-]+[A-Za-z]\b){2})", text)
    if m and m[1][0].lower() == m[2].lower() and m[1].lower() not in LETTER_WORDS and m[1].lower() not in NATO: return " " * m.end() + text[m.end():]
    return text


def parse(text: str, keep_words: bool = True) -> str:
    """Characters heard, upper case. An ordinary word is kept as its letters when keep_words is true
    (speech-to-text often joins J-O-H-N into John), otherwise dropped."""
    return "".join(c for c, _, _ in parse_spans(text, keep_words))


def _code_like(w: str) -> bool: return len(w) == 1 or w.isdigit() or w in UNITS or w in TEENS or w in TENS or w in REPEAT


def chatter(text: str) -> bool:
    """True for ordinary talk with nothing spelled in it ("what do you need"), so it isn't stored as a value."""
    tok = _tokens(text)[0]
    words = [w for w in tok if len(w) > 1 and not _code_like(w) and w not in NATO and w not in LETTER_WORDS]
    return bool(TALK & set(tok)) and len(words) >= 2 and sum(map(_code_like, tok)) < 2


TALK = set("what why how who when where do does can could would hold hello hi please repeat sorry understand mean want need wait minute moment".split())
LINKS = {"in", "and", "an", "isn't", "like", "for", "as"}
_SKIP = LINKS | {"a", "the", "is", "it", "he", "she", "i", "was", "on"}


def cue_words(text: str, vocabulary: dict[str, str], asked: bool = False) -> str | None:
    """Letters from an answer given with a word per letter, or None when it isn't one.

    Speech-to-text turns "P as in Peter, T as in Tom" into sentences: "He is in Peter. He is in Tom." The letter names are lost
    but the words survive, so read only the words: a known cue word anywhere, or whatever word follows "in"/"and"/"isn't".
    asked=True: the agent has just asked for a word per letter, so words it doesn't know count too."""
    tok, _ = _tokens(text)
    out, known = [], 0
    for i, w in enumerate(tok):
        if w in vocabulary and len(w) > 2:
            out.append(vocabulary[w]); known += 1
        elif i and tok[i - 1] in LINKS and w not in _SKIP and len(w) > 2 and w not in UNITS:
            out.append(w[0].upper())
        elif w in UNITS and w != "o'":
            if not (w in ("oh", "zero") and any(x in vocabulary for x in tok[i + 1:i + 4])): out.append(UNITS[w])   # "Oh, as in Larry"
        elif w.isdigit():
            out.append(w)
    links = sum(w in LINKS for w in tok)
    return "".join(out) if known >= 2 and known >= len(out) / 2 or asked and links >= 2 and len(out) >= 2 else None
