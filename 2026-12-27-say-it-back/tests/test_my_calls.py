import wave, numpy as np, os, pytest
from evals import my_calls as M
def test_report(tmp_path):
    p = tmp_path / "c.csv"; p.write_text("truth,text,line\nGarcía,G A R C I A,X\nSmith,F M I T H,PCMU\nSmith,S M I T H,G722\n415-023,four one five oh two three,PCMU\nAB12,A as in apple B as in boy one two,PCMU\n,x,PCMU\n")
    rows = M.load(p); assert [r["kind"] for r in rows] == ["name", "name", "name", "digits", "code"]; out = M.report(rows)
    assert "S>F 1" in out and "0/1" in out.split("name    PCMU")[1].split("\n")[0] and "1/1" in out.split("name    G722")[1].split("\n")[0]
    assert "1/1" in out.split("digits")[1].split("\n")[0] and "1/1" in out.split("code")[1].split("\n")[0]
def test_columns_missing(tmp_path):
    p = tmp_path / "c.csv"; p.write_text("a,b\n1,2\n")
    with pytest.raises(SystemExit): M.load(p)
def test_two_recognisers(tmp_path, capsys):
    p = tmp_path / "c.csv"; p.write_text("truth,kind,text,text2\n4150231234,,four one five oh two three one two three four,415-023-1234\n+1 4150231234,,4150231234,415 023 1234\n,digits,4 1 5,4 1 9\nSMITH,,F M I T H,F M I T H\n,,A B,A C\n77,,,\n"); M.main(p); out = capsys.readouterr().out
    assert "2/4" in out.split("two recognisers")[1].split("digits")[1].split("\n")[0] and "2/2; at least 34" in out, out
    assert "415 / 419" in out and "FMITH / FMITH, really SMITH" in out and "line 6: no truth" in out, out
def test_two_that_never_agree(tmp_path, capsys):
    p = tmp_path / "c.csv"; p.write_text("truth,text,text2\nVANCE,B A N C E,V A N C E\n"); M.main(p); assert "they never agreed" in capsys.readouterr().out
def test_new_calls_still_get_the_name_list():
    from evals import calls, name_list
    assert calls.load is name_list.load
def test_the_calls_kept_here_give_the_saved_reports():
    import subprocess, sys
    for env, name in (({}, "calls_held"), ({"NOTICE": "0.8"}, "calls_held_missed"), ({"SECOND": "kroko"}, "calls_held_kroko")):
        out = subprocess.run([sys.executable, "-m", "evals.calls", "report", "held"], env={**os.environ, **env}, capture_output=True, text=True).stdout
        assert out.split() == open(f"results/{name}.txt").read().split(), name
def test_no_second_column_no_second_table(tmp_path, capsys):
    p = tmp_path / "c.csv"; p.write_text("truth,text\nSMITH,S M I T H\n"); M.main(p); assert "two rec" not in capsys.readouterr().out
def test_interval(): lo, hi = M.interval(9, 10); assert 55 < lo < 65 and 97 < hi < 100
@pytest.mark.skipif(not os.path.isdir("/tmp/an4/an4") or not os.path.isdir("/tmp/models"), reason="needs the recordings and models")
def test_wav(tmp_path, capsys):
    from evals import an4
    u = next(u for u in an4.load() if u["id"] == "cen1-mdcs2-b"); x, sr = an4.audio(u["path"])
    with wave.open(str(tmp_path / "a.wav"), "w") as w: w.setparams((1, 2, sr, 0, "NONE", "")); w.writeframes((x * 32767).astype("<i2").tobytes())
    (tmp_path / "c.csv").write_text(f"truth,wav\n{u['ref']},{tmp_path}/a.wav\n"); M.main(tmp_path / "c.csv"); assert "1/1" in capsys.readouterr().out
