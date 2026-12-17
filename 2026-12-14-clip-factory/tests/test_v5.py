from clipfactory import score as S
from clipfactory import tune as T


def _segs(texts, dur=4.0, gap=0.3):
    out, t = [], 0.0
    for x in texts:
        out.append({"start": t, "end": t + dur, "text": x, "rms": 0.1, "rate": 2.5})
        t += dur + gap
    return out


def _win(segs, i, j):
    return {"i": i, "j": j, "start": segs[i]["start"], "end": segs[j]["end"]}


def _raw(segs, i, j):
    idf = S._idf(segs)
    return S.raw_features(_win(segs, i, j), segs, idf, 0.1, 2.5)


def test_invite_before_window():
    segs = _segs(["Oh, I love this one. Tell it.", "So we had a customer who called nine times.", "She hung up.", "Ok."])
    assert _raw(segs, 1, 2)["invite"] == 1.0
    assert _raw(segs, 2, 3)["invite"] == 0.0


def test_reaction_after_window_and_flat_ack():
    segs = _segs(["So we had a customer.", "She yelled and hung up.", "That's incredible.", "Ok."])
    assert _raw(segs, 0, 1)["reaction"] == 1.0
    segs2 = _segs(["So we had a customer.", "She yelled and hung up.", "Okay. Cool.", "Next."])
    assert _raw(segs2, 0, 1)["reaction"] == -0.5


def test_vague_references_counted():
    a = _raw(_segs(["Basically the thing from before, same as last time.", "Kind of stuff."]), 0, 1)["vague"]
    b = _raw(_segs(["Twenty grams of salt per kilo.", "Mold grew in a week."]), 0, 1)["vague"]
    assert a > 0 and b == 0


def test_frozen_default_ignores_new_features():
    assert all(S.DEFAULT_WEIGHTS[k] == 0.0 for k in S.NEW_FEATURES)


def test_auc():
    assert T.auc([3, 4], [1, 2]) == 1.0
    assert T.auc([1], [1]) == 0.5
    assert T.auc([0], [1, 2]) == 0.0


def test_joined_keeps_break():
    from clipfactory.edges import joined_keeps_break as j
    assert j("Two systems, which is what we started with, except now each one", "Two systems which is what we started with.") is False
    assert j("And that was it. Okay, next question.", "And that was it.") is True
    assert j("something else entirely", "And that was it.") is None


def test_judge_rerank_with_fake_model():
    from clipfactory import judge as J
    texts = [f"Sentence number {n} about topic {n % 5}." for n in range(60)]
    segs = [{"start": n * 5.0, "end": n * 5.0 + 4.6, "text": t, "rms": 0.1, "rate": 2.5} for n, t in enumerate(texts)]
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins, S.TUNED_WEIGHTS)
    seen = {}

    def fake(prompt):
        seen["p"] = prompt
        n = prompt.count("### id")
        # love the last candidate, hate the rest
        return json.dumps([{"id": i, "score": 10 if i == n - 1 else 1} for i in range(n)])

    import json
    _, chosen = J.rerank(segs, wins, k=2, complete=fake, top_n=6)
    assert "Before:" in seen["p"] and "After:" in seen["p"]
    assert len(chosen) == 2 and any(c.get("judge") == 1.0 for c in chosen)


def test_judge_parse_is_forgiving():
    from clipfactory.judge import parse_ratings
    assert parse_ratings('Sure! [{"id": 1, "score": 10}, {"id": 9, "score": 3}, {"x": 1}]', 2) == [None, 1.0]
    assert parse_ratings("no json here", 3) == [None, None, None]


def test_pick_respects_edge_veto():
    segs = [{"start": n * 5.0, "end": n * 5.0 + 4.6, "text": f"Sentence {n}.", "rms": 0.1, "rate": 2.5} for n in range(30)]
    wins = S.featurize(segs, S.make_windows(segs))
    S.score(wins, S.TUNED_WEIGHTS)
    banned = {9}
    chosen = S.pick(wins, 3, edge_ok=lambda k: k not in banned)
    assert chosen and all(c["i"] - 1 not in banned and c["j"] not in banned for c in chosen)


def test_edgechecker_trusts_resegment_cuts():
    from clipfactory.edges import EdgeChecker

    class Boom:
        def create_stream(self):
            raise AssertionError("should not decode")
    segs = [{"start": 0, "end": 2, "text": "A.", "split_from": [0, 5]}, {"start": 2.1, "end": 5, "text": "B.", "split_from": [0, 5]}]
    assert EdgeChecker(segs, None, Boom()).ok_after(0) is True
    assert EdgeChecker(segs, None, Boom()).ok_after(1) is True  # last segment: nothing after it


def test_tuned_weights_have_provenance():
    assert S.TUNED_WEIGHTS["housekeeping"] < 0 and S.TUNED_WEIGHTS["sustained"] > 0
    assert set(S.TUNED_WEIGHTS) == set(S.DEFAULT_WEIGHTS)
