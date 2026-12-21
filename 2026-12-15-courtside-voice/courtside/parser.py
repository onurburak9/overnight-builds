"""Turn one call's text into a typed event. Rule based, roster aware, with a confidence score."""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from .names import Roster

NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
       "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
       "twenty": 20, "thirty": 30}

UNDO = [r"\bscratch that\b", r"\bundo\b", r"\bstrike that\b", r"\bcancel that\b", r"\bnever ?mind\b", r"\berase that\b",
        r"\bdelete that\b", r"\btake that back\b", r"\bdisregard\b"]
MISS = [r"\bno good\b", r"\bmiss(es|ed)?\b", r"\bbricks?\b", r"\bbricked\b", r"\bno\b(?! that)", r"\bair ?balls?\b", r"\bnope\b", r"\bblew\b", r"\bblows?\b", r"\boff\b$", r"\bwide\b", r"\bclanked\b",
        r"\bshort\b", r"\bclanks?\b", r"\bout\b", r"\boff the rim\b", r"\brims? out\b"]
MADE = [r"\bgood\b", r"\bmakes?\b", r"\bmade\b", r"\bhits?\b", r"\bscores?\b", r"\bbuckets?\b", r"\bsplash\b",
        r"\bdrains?\b", r"\bnails?\b", r"\bcash\b", r"\bin\b", r"\bknocks? down\b", r"\bbangs?\b", r"\bburies\b"]
TWO = [r"\btwo\b", r"\b2\b", r"\blayups?\b", r"\bjumpers?\b", r"\bdunks?\b", r"\bjump ?shot\b", r"\bfloaters?\b",
       r"\bmid ?range\b", r"\bputback\b", r"\bhook\b", r"\bfinger ?roll\b", r"\bbank shot\b", r"\bpull ?up\b", r"\bdeuce\b", r"\bbuckets?\b", r"\bscores?\b", r"\bputs? it back\b", r"\bput back\b", r"\binside\b", r"\bpaint\b", r"\bmisses\b", r"\bmissed\b", r"\bbricks?\b", r"\bhits?\b", r"\bair ?balls?\b", r"\bshot\b"]
THREE = [r"\bthree\b", r"\b3\b", r"\btrey\b", r"\bfrom deep\b", r"\bthree pointer\b", r"\btriple\b", r"\bdowntown\b",
         r"\bfrom three\b", r"\bfrom outside\b", r"\blong range\b", r"\bbeyond the arc\b"]
FT = [r"\bfree throws?\b", r"\bfree\b", r"\bfoul shot\b", r"\bfrom the line\b", r"\bat the line\b", r"\bft\b", r"\bcharity\b"]
REB = [r"\bboards?\b", r"\brebounds?\b", r"\bcarom\b", r"\bglass\b", r"\bboarded\b"]
OREB = [r"\boffensive\b", r"\bo board\b", r"\bputback\b"]
AST = [r"\bassists?\b", r"\bdimes?\b", r"\bdished\b", r"\bfeeds?\b", r"\bfrom\b", r"\bhelpers?\b", r"\bdish\b", r"\bpass\b", r"\bhook(ed)? up\b"]
STL = [r"\bsteals?\b", r"\bpicks? (it )?off\b", r"\bpick ?pocket\b", r"\bswipes?\b", r"\bstole\b", r"\bstrips?\b", r"\btakes? it away\b", r"\bpicked\b"]
BLK = [r"\bblocks?\b", r"\bblocked\b", r"\breject(s|ed)?\b", r"\brejection\b", r"\bswats?\b", r"\bstuffs?\b", r"\bdenied\b"]
TOV = [r"\bturnovers?\b", r"\bturns? it over\b", r"\btravels?\b", r"\btraveling\b", r"\bloses? it\b", r"\bdouble dribble\b",
       r"\bthrows? it away\b", r"\bout of bounds\b", r"\bto\b(?= )"]
FOUL = [r"\bfouls?\b", r"\bfouled\b", r"\breach(ing)?\b", r"\bcharge\b", r"\bhacked?\b"]
SUB = [r"\bin for\b", r"\bsubs? (in|for)\b", r"\bcoming in for\b", r"\breplaces?\b", r"\bfor\b(?= \w+$)", r"\b\w+ in,? \w+ out\b"]
AND1 = [r"\band one\b", r"\band 1\b", r"\band won\b"]
FIX_PLAYER = [r"\bno,? that was\b", r"\bthat was\b", r"\bnot \w+,? (it was )?\w+\b", r"\bmy bad,? \w+\b",
              r"\bactually\b", r"\bi mean\b", r"\bwrong (guy|player)\b", r"\bi meant\b", r"\bchange (that|it) to (?!a |three|two|\d)\w+", r"\bshould be \w+\b(?<!three)(?<!two)"]
FIX_POINTS = [r"\bmake that a (two|three|2|3)\b", r"\bthat was a (two|three|2|3)\b", r"\bit was a (two|three|2|3)\b",
              r"\bchange (that|it) to a (two|three|2|3)\b", r"\bfoot on the line\b", r"\bit was a three\b", r"\bmake it a (two|three|2|3)\b", r"\bshould be a (two|three|2|3)\b", r"\bchange (that|it) to (a )?(two|three|2|3)\b", r"\bwas a (two|three|2|3)\b"]

STOP = set("""a an the and with for from on in of to that it is was no not good miss misses missed by at his her their
he she they its two three free throw throws one board boards rebound rebounds assist assists steal steals block blocks
turnover turnovers foul fouls layup layups jumper jumpers dunk dunks shot shots point pointer pointers off made makes make
gets got take takes takes nice great big get offensive defensive with the dime dimes deep scratch undo by number
team blue gray grey ball line foot me i mean actually my bad that's thats what's whats let's lets go come on yeah okay ok
up down hit hits scores score bucket buckets brick bricks short long range outside arc beyond downtown pull putback hook
another again just wow man guys""".split())


def any_re(pats, text):
    return any(re.search(p, text) for p in pats)


@dataclass
class Event:
    kind: str                     # shot, reb, ast, stl, blk, tov, foul, sub, undo, fix_player, fix_points, and1, none
    player: str | None = None
    team: str | None = None
    points: int | None = None     # 1, 2, 3 for shots
    made: bool | None = None
    assist: str | None = None
    offensive: bool | None = None
    other: str | None = None      # sub: player going out
    confidence: float = 1.0
    reasons: list[str] = field(default_factory=list)
    text: str = ""

    def key(self):
        """What 'exact event' compares."""
        return (self.kind, self.player, self.points, self.made, self.assist, self.other)

    def to_dict(self):
        return asdict(self)


TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
CHATTER = [r"\bhow many\b", r"^(did|does|do|is|are|was|what|who|where|when|why|can|should)\b", r"\byou'?re\b",
           r"\byour\b", r"\btrouble\b", r"\bcareful\b", r"\bwatch\b", r"\bnice\b", r"\bhustle\b", r"\bopen\b$",
           r"\bcome on\b", r"\blet'?s go\b", r"\bdefense\b"]


def numbers_to_digits(t: str) -> str:
    toks = t.split()
    out = []
    i = 0
    while i < len(toks):
        w = toks[i]
        if w in TENS:
            n = TENS[w]
            if i + 1 < len(toks) and toks[i + 1] in NUM and NUM[toks[i + 1]] < 10:
                n += NUM[toks[i + 1]]
                i += 1
            out.append(str(n))
        else:
            out.append(w)
        i += 1
    return " ".join(out)


def normalize(text: str) -> str:
    t = text.lower()
    q = "?" in t
    t = t.replace("-", " ").replace("’", "'")
    t = re.sub(r"[^a-z0-9' ]", " ", t)
    t = re.sub(r"'s\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\b(uh+|um+|okay|ok|so|alright|and uh)\b", " ", t)
    t = numbers_to_digits(re.sub(r"\s+", " ", t).strip())
    return t + (" ?" if q else "")


class Parser:
    VERSION = "v2"

    def __init__(self, roster: Roster):
        self.roster = roster

    def _players(self, t: str):
        """Return list of (index, Player, score, close) found in order."""
        toks = t.split()
        found = []
        i = 0
        while i < len(toks):
            tok = toks[i]
            if tok in ("number", "num", "jersey") and i + 1 < len(toks):
                nxt = toks[i + 1]
                n = int(nxt) if nxt.isdigit() else NUM.get(nxt)
                if n is not None:
                    ps = self.roster.by_number(n)
                    if len(ps) == 1:
                        found.append((i, ps[0], 1.0, []))
                    elif ps:
                        found.append((i, ps[0], 0.5, ps[1:]))
                    i += 2
                    continue
            if tok not in STOP and not tok.isdigit() and len(tok) > 1:
                p, s, close = self.roster.match(tok)
                if p is not None:
                    if not found or found[-1][1] is not p:
                        found.append((i, p, s, close))
            i += 1
        return found

    def parse(self, text: str) -> Event:
        t = normalize(text)
        ev = self._parse(t)
        ev.text = text
        return ev

    def _jerseys(self, t: str) -> str:
        """Replace 'number 12' (and bare jersey numbers other than 1-3) by the player's name."""
        def val(w):
            return int(w) if w.isdigit() else NUM.get(w)
        toks = t.split()
        out = []
        i = 0
        while i < len(toks):
            w = toks[i]
            if w in ("number", "num", "jersey", "no") and i + 1 < len(toks) and val(toks[i + 1]) is not None:
                ps = self.roster.by_number(val(toks[i + 1]))
                if len(ps) == 1:
                    out.append(ps[0].name.lower()); i += 2; continue
            n = val(w)
            if n is not None and n not in (1, 2, 3) and w not in ("one",):
                ps = self.roster.by_number(n)
                if len(ps) == 1:
                    out.append(ps[0].name.lower()); i += 1; continue
            out.append(w)
            i += 1
        return " ".join(out)

    def _parse(self, t: str) -> Event:
        if not t:
            return Event("none", confidence=1.0, reasons=["empty"])
        t = self._jerseys(t)
        if (t.endswith(" ?") or any_re(CHATTER, t)) and not any_re(UNDO + FIX_POINTS, t):
            return Event("none", confidence=0.8, reasons=["question or chatter"])
        players = self._players(t)
        conf = min([s for _, _, s, _ in players], default=1.0)
        reasons = []
        for _, p, s, close in players:
            if close:
                reasons.append(f"name close to {', '.join(c.name for c in close)}")
                conf = min(conf, 0.5)
            elif s < 1.0:
                reasons.append(f"fuzzy name {p.name} ({s:.2f})")

        def ev(kind, **kw):
            e = Event(kind, confidence=round(conf, 2), reasons=reasons, **kw)
            if e.player and e.team is None:
                pl = self.roster.by_name.get(e.player.lower())
                e.team = pl.team if pl else None
            return e

        if any_re(UNDO, t):
            return Event("undo", confidence=1.0)
        if any_re(FIX_POINTS, t):
            m = re.search(r"\b(two|three|2|3)\b", t)
            pts = {"two": 2, "three": 3, "2": 2, "3": 3}[m.group(1)] if m else 3
            return Event("fix_points", points=pts, confidence=1.0)
        if any_re(FIX_PLAYER, t) and players:
            return ev("fix_player", player=players[-1][1].name)
        if any_re(AND1, t) and not any_re(THREE + TWO, t):
            return ev("and1", player=players[0][1].name if players else None)
        if any_re(SUB, t) and len(players) >= 2:
            return ev("sub", player=players[0][1].name, other=players[1][1].name)

        names = [p for _, p, _, _ in players]
        is_ft = any_re(FT, t)
        is3 = any_re(THREE, t) and not is_ft
        is2 = any_re(TWO, t) and not is3 and not is_ft
        shotish = is_ft or is3 or is2
        if shotish:
            if not names:
                return Event("none", confidence=0.3, reasons=["shot with no player"])
            shooter = names[0]
            assist = None
            if len(names) > 1 and any_re(AST, t):
                assist = names[1].name
            # assist word before shooter: "assist Ana, Mike three"
            first_ast = min((m.start() for p in AST for m in re.finditer(p, t)), default=None)
            if assist is None and len(names) > 1 and first_ast is not None:
                assist = names[1].name
            made_hint = any_re(MADE, t)
            miss = any_re(MISS, t)
            if miss and not re.search(r"\bno good\b", t) and made_hint and re.search(r"\bgood\b", t):
                miss = False
            made = not miss
            if not miss and not made_hint:
                reasons.append("result not said, assumed made")
                conf = min(conf, 0.7)
            pts = 1 if is_ft else 3 if is3 else 2
            e = ev("shot", player=shooter.name, points=pts, made=made, assist=assist if made else None)
            if any_re(AND1, t):
                e.reasons = e.reasons + ["and one"]
            return e
        if any_re(REB, t) and names:
            return ev("reb", player=names[0].name, offensive=any_re(OREB, t))
        if any_re(STL, t) and names:
            return ev("stl", player=names[0].name)
        if any_re(BLK, t) and names:
            return ev("blk", player=names[0].name)
        if any_re(FOUL, t) and names:
            return ev("foul", player=names[0].name)
        if any_re(TOV, t) and names and not any_re([r"\bto\b"], t.replace("turn", "")) or (any_re(TOV[:-1], t) and names):
            return ev("tov", player=names[0].name)
        if any_re(AST, t) and names and not any_re([r"\bfrom\b"], t):
            return ev("ast", player=names[0].name)
        return Event("none", confidence=0.9 if not names else 0.6, reasons=["no call pattern"])
