import json, os, pickle, subprocess, sys
import numpy as np, pytest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + "/model")
from data import context_features, option_features, FEATS
from aim import aim_features
from choose import frame_features, soft
W = os.environ.get("SB_OUT", "/tmp/work"); F = {f: i for i, f in enumerate(FEATS)}


def test_open_lane_and_blocked_lane():
    a = option_features([60, 40], [[80, 40]], [[70, 55], [100, 40]])[0]; b = option_features([60, 40], [[80, 40]], [[70, 40.5], [100, 40]])[0]
    assert a[F["lane"]] == pytest.approx(15) and b[F["lane"]] == pytest.approx(.5)
    assert b[F["margin"]] < 0 < a[F["margin"]] and b[F["cone"]] > a[F["cone"]]


def test_defender_behind_the_passer_does_not_block():
    x = option_features([60, 40], [[80, 40]], [[50, 40], [110, 10]])[0]; assert x[F["lane"]] == pytest.approx(10)


def test_mirror_image_is_the_same_pass():
    m, o = np.array([[80, 30], [70, 60.]]), np.array([[75, 35], [90, 44.]])
    f = lambda a: np.c_[a[:, 0], 80 - a[:, 1]]
    assert np.allclose(option_features([60, 30], m, o), option_features([60, 50], f(m), f(o)))


def test_context_angles():
    c = context_features(np.array([60, 40.]), [[70, 40], [50, 40]], [50, 40], [60, 20], 2)
    assert c[0, 0] == pytest.approx(0) and c[1, 0] == pytest.approx(np.pi) and c[0, 2] == pytest.approx(np.pi / 2)


def test_cut_pass_still_points_at_the_target():
    x = aim_features([0, 0], [5, 0], [[20, 0], [5, 6]]); assert x[0, 0] == pytest.approx(0) and x[1, 0] > .5


@pytest.fixture(scope="module")
def K(): return json.load(open(R + "/page/moments.json"))


def py_price(k):
    comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]; ch, cols = pickle.load(open(W + "/choice.pkl", "rb"))["positions + what the passer just did"]
    ball = np.array(k["ball"]); m = np.array([a[:2] for a in k["m"]]); o = np.array([a[:2] for a in k["o"]])
    X = option_features(ball, m, o).astype("f4").astype(float); C = context_features(ball, m, k["cf"], k["came"], k["held"]).astype("f4").astype(float)
    p = comp.predict(X); own = np.zeros(len(m), int); A = np.hstack([X, C, frame_features(X, p, own, np.array([0]))])
    return p, soft(ch.predict(A[:, cols]), own, np.array([0]))


def test_browser_matches_python(K, tmp_path):
    """every moment, plus the same moments with one opponent dragged somewhere else"""
    r = np.random.default_rng(0); L = K + [dict(k, o=[[float(r.uniform(k["ball"][0] - 5, 118)), float(r.uniform(2, 78)), 0]] + k["o"][1:]) for k in K[:200]]
    f = tmp_path / "k.json"; f.write_text(json.dumps(L)); J = json.loads(subprocess.run(["node", R + "/tests/parity.js", str(f)], capture_output=True, text=True, check=True).stdout)
    assert len(J) >= 500; worst = 0
    for k, j in zip(L, J):
        p, q = py_price(k); worst = max(worst, np.abs(p - j["arrive"]).max(), np.abs(q - j["pick"]).max())
    print("largest gap", worst); assert worst < 1e-6


def test_no_moment_from_a_match_used_for_training(K):
    import pandas as pd
    P = pd.read_pickle(W + "/labelled.pkl"); s = dict(zip(P.id.str[:8], P.split)); assert {s[k["id"]] for k in K} == {"game"}


def test_moments_are_playable(K):
    for k in K:
        assert len(k["m"]) >= 6 and 0 <= k["t"] < len(k["m"]) and k["then"] and k["who"] != "?" and k["to"] != "?"


def test_stepping_into_the_lane_never_helps(K):
    """Slide any opponent straight into the lane. The odds may only rise if he was marking the receiver or passer and left them."""
    comp = pickle.load(open(W + "/models.pkl", "rb"))["comp"]; r = np.random.default_rng(1); left, stay = [], []
    for _ in range(500):
        k = K[r.integers(len(K))]; b = np.array(k["ball"]); m = np.array(k["m"])[:, :2]; o = np.array(k["o"])[:, :2]; j = r.integers(len(m)); v = m[j] - b
        i = r.integers(len(o)); t = np.clip((o[i] - b) @ v / (v @ v), .05, .95); foot = b + v * t; Z = []
        for s in np.linspace(0, 1, 6):
            q = o.copy(); q[i] = o[i] + (foot - o[i]) * s; Z.append(option_features(b, m[j:j + 1], q)[0])
        Z = np.array(Z); d = np.diff(comp.predict(Z)); c = [F["near"], F["press"], F["press2"]]
        freed = (np.diff(Z[:, c], axis=0) > 1e-6).any(1)
        stay += list(d[~freed]); left += list(d[freed])
    print("steps %d, worst rise %.6f; steps leaving a man %d, worst rise %.3f" % (len(stay), max(stay), len(left), max(left)))
    assert max(stay) < 1e-9 and max(left) < .03


def test_luck_is_an_exact_sign_test():
    from scipy.stats import binomtest
    js = json.loads(subprocess.run(["node", "-e", "const C=require('%s/page/core.js');console.log(JSON.stringify([[0,9],[2,11],[5,5],[0,0],[40,22]].map(a=>C.luck(...a))))" % R], capture_output=True, text=True, check=True).stdout)
    assert js[3] == 1 and all(j == pytest.approx(binomtest(a, a + b).pvalue) for j, (a, b) in zip([js[0], js[1], js[2], js[4]], [(0, 9), (2, 11), (5, 5), (40, 22)]))


def test_reader_table_is_whole():
    """the page's claims name these players; a clash of file names once dropped them"""
    L = json.load(open(R + "/page/readers.json")); p = [r["p"] for r in L]; x = [r["x"] for r in L]
    assert len(L) > 100 and {"Lionel Messi", "Toni Kroos"} <= set(p) and x == sorted(x) and all(r["n"] >= 300 and r["lo"] <= len(L) - i <= r["hi"] for i, r in enumerate(L) if i > len(L) - 8)


def test_boards_add_up():
    """24 cells a player, each side adding to every pass, and the headline's numbers"""
    r = json.load(open(R + "/page/readers.json"))
    for p in r:
        assert len(p["s"]) == 24
        for j in (0, 1): assert abs(sum(c[j] for c in p["s"]) - 1000) <= 12, p["p"]
    ahead = {p["p"]: [sum(p["s"][d * 3 + l][j] for d in (7, 0, 1) for l in range(3)) for j in (0, 1)] for p in r}
    gap = sorted(ahead, key=lambda n: ahead[n][1] - ahead[n][0]); assert gap[0] == "Toni Kroos"
    both = {p["p"]: p["f"] for p in r if "f" in p}; assert len(both) == 116 and max(both, key=lambda n: both[n][0]) == "Toni Kroos"


def test_one_player_sets(K):
    for p in {k["who"] for k in K if k.get("by")}: assert sum(k["who"] == p and "gem" not in k for k in K) >= 16
    assert len({k["id"] for k in K}) == len(K)


def test_team_page_numbers_come_from_the_raw_matches():
    """second-half open-play chances and the shares on the buttons, worked out again without the model code"""
    D = os.environ.get("SB_DATA", "/tmp/data"); T = json.load(open(R + "/page/teams.json")); names = {}
    for a in os.listdir(D + "/matches"):
        for b in os.listdir(f"{D}/matches/{a}"):
            for m in json.load(open(f"{D}/matches/{a}/{b}")): names[(m["home_team"]["home_team_name"], m["away_team"]["away_team_name"], m["season"]["season_name"], m["competition"]["competition_name"], m["home_score"], m["away_score"])] = m["match_id"]
    for r in T["m"][::40]:
        ev = json.load(open(f"{D}/events/{names[(r[0], r[1], r[3], r[2], *r[4])]}.json")); y = 0
        for e in ev:
            if e["type"]["name"] == "Shot" and e["period"] == 2 and e["shot"]["type"]["name"] == "Open Play" and e["play_pattern"]["name"] not in ("From Free Kick", "From Corner", "From Penalty", "Other"): y += e["shot"]["statsbomb_xg"] * (1 if e["team"]["name"] == r[0] else -1)
        assert r[9] == pytest.approx(y, abs=1e-3)
    for i, k in enumerate(("surprise", "forward", "arrive", "plain")):
        s = [np.sign(r[5 + i]) == np.sign(r[9]) for r in T["m"] if r[5 + i] and r[9]]; assert round(100 * np.mean(s)) == T["rate"][k][0]


def test_time_on_the_ball_counts_from_its_arrival():
    from data import on_ball
    E = lambda n, p, s, **k: {"type": {"name": n}, "player": {"id": p}, "period": 1, "timestamp": "00:00:%06.3f" % s, "team": {"id": 1}, **k}
    first = [E("Pass", 1, 1), E("Ball Receipt*", 2, 2), E("Pass", 2, 2)]; assert on_ball(first, 2) == (0, True)
    still = [E("Pass", 1, 1), E("Ball Receipt*", 2, 2), E("Pressure", 9, 3), E("Pass", 2, 4)]; assert on_ball(still, 3) == (2, True)  # no carry logged, yet two seconds
    won = [E("Pass", 9, 1), E("Ball Recovery", 2, 2), E("Pass", 2, 2.5)]; assert on_ball(won, 2) == (.5, False)


def test_runup_uses_only_the_past():
    from sees_all import earlier
    ev = [dict(id=str(i), period=1, timestamp="00:00:%06.3f" % t, team=dict(id=tm), location=[50, 40]) for i, (t, tm) in enumerate([(1, 1), (2, 2), (3.2, 1), (4, 1), (4.5, 1), (4.6, 1)])]
    fr = {str(i): dict(freeze_frame=[dict(location=[10 + i, 20], teammate=True)]) for i in range(6)}
    dt, who = earlier(ev, fr, 3); assert abs(dt - .8) < 1e-6 and who[0] == (12, 20, True)  # 0.8 s before, never event 3 or later
    del fr["2"]; dt, who = earlier(ev, fr, 3); assert abs(dt - 2) < 1e-6 and who[0] == (109, 60, False)  # the other side's event is turned round
    del fr["1"], fr["0"]; assert earlier(ev, fr, 3) is None


def test_runup_links_people_once():
    from runup import link
    assert link([[10, 10], [12, 10]], [(11, 10), (13, 10)], 1.0) == [[11.0, 10.0], [13.0, 10.0]]
    assert link([[10, 10]], [(40, 10)], 1.0) == [None]
