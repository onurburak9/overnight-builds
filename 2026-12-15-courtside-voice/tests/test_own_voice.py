import numpy as np, pytest
from pathlib import Path
from courtside import own_voice
from courtside.audio import write_wav, MODELS
from courtside.parser import Parser
from courtside.score_text import load_roster


def test_card_is_deterministic_and_covers_names():
    a, b = own_voice.make_card(30), own_voice.make_card(30)
    assert a == b and len(a) == 30
    assert [x["n"] for x in a] == list(range(1, 31))
    assert all(x["label"]["kind"] != "none" for x in a)
    names = {p.name for p in load_roster().players}
    assert names <= {x["label"].get("player") for x in a}
    assert len({x["label"]["kind"] for x in a}) >= 8


def test_score_dir_with_fake_asr(tmp_path):
    card = own_voice.make_card(4)
    for c in card[:3]:   # 4th left unrecorded
        write_wav(tmp_path / f"{c['n']:02d}.wav", np.zeros(1600, np.float32))
    said = iter([card[0]["text"], "something else", card[2]["text"]])
    p = Parser(load_roster())
    r = own_voice.score_dir(tmp_path, card, p.parse, lambda x: next(said))
    assert r["scored"] == 3 and r["missing"] == [4]
    ok = [x["ok"] for x in r["rows"]]
    assert ok[1] is False and r["wer"] > 0


@pytest.mark.skipif(not (MODELS / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8").exists(), reason="models not downloaded")
def test_score_dir_end_to_end_with_piper(tmp_path):
    from courtside.audio import say
    card = own_voice.make_card(3)
    for c in card:
        a = say(c["text"], 77)
        import soundfile as sf   # stereo 44.1 kHz float file, like a phone export
        from courtside.audio import resample
        b = resample(a, 16000, 44100)
        sf.write(str(tmp_path / f"{c['n']:02d}.wav"), np.stack([b, b], axis=1), 44100, subtype="FLOAT")
    parse, tr = own_voice._default_pipeline()
    r = own_voice.score_dir(tmp_path, card, parse, tr)
    assert r["scored"] == 3 and r["call_acc"] is not None and all(x["heard"] for x in r["rows"])


def test_loop_guard():
    from courtside.loop_guard import has_loop, guarded
    assert has_loop("Kai Kai Kai. Kai assist")
    assert not has_loop("Kai assist, Kai again")
    assert guarded("Kai Kai Kai Kaiasist", lambda: "Kai assist") == ("Kai assist", True)
    assert guarded("Kai assist", lambda: 1 / 0) == ("Kai assist", False)
    assert guarded("Kai Kai Kai", lambda: "Kai Kai Kai foul", lambda: "Kai foul") == ("Kai foul", True)
