"""Score a whole game: per-line accuracy, final event log precision/recall, box score cells wrong."""
from __future__ import annotations
import json, importlib, collections, sys
from .parser import Event
from .game import Game, STATS
from .score_text import load_roster, label_key, ev_key, ROOT


def label_event(l, roster) -> Event:
    e = Event(l["kind"], player=l.get("player"), points=l.get("points"), made=l.get("made"),
              assist=l.get("assist"), offensive=l.get("offensive"), other=l.get("other"))
    if e.player and e.player.lower() in roster.by_name:
        e.team = roster.by_name[e.player.lower()].team
    return e


def final_keys(g: Game):
    return collections.Counter((e.kind, e.player, e.points, e.made, e.assist) for e in g.log)


def score_game(lines, hyp_texts, parser, roster):
    truth, hyp = Game(roster), Game(roster)
    line_ok = 0
    per_line = []
    for line, text in zip(lines, hyp_texts):
        te = label_event(line["label"], roster)
        truth.apply(te)
        he = parser.parse(text)
        hyp.apply(he)
        ok = ev_key(he) == label_key(line["label"])
        line_ok += ok
        per_line.append({"ref": line["text"], "hyp": text, "ok": ok, "label": line["label"], "event": he.to_dict()})
    T, H = final_keys(truth), final_keys(hyp)
    tp = sum((T & H).values())
    tb, hb = truth.box(), hyp.box()
    cells = sum(1 for p in tb for s in STATS if tb[p][s] != hb[p][s])
    nonzero = sum(1 for p in tb for s in STATS if tb[p][s])
    return {"lines": len(lines), "line_acc": line_ok / len(lines), "events_true": sum(T.values()),
            "events_hyp": sum(H.values()), "precision": tp / max(1, sum(H.values())),
            "recall": tp / max(1, sum(T.values())), "box_cells_wrong": cells, "box_cells_nonzero": nonzero,
            "score_true": truth.score(), "score_hyp": hyp.score(),
            "false_events_from_chatter": sum(1 for pl in per_line if pl["label"]["kind"] == "none" and pl["event"]["kind"] != "none"),
            "per_line": per_line}


def load_games(path=ROOT / "data/blind/games.jsonl"):
    return [json.loads(l) for l in open(path)]


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "courtside.parser"
    roster = load_roster()
    P = importlib.import_module(m).Parser(roster)
    for g in load_games():
        r = score_game(g["lines"], [l["text"] for l in g["lines"]], P, roster)
        print(g["game"], {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "per_line"})
