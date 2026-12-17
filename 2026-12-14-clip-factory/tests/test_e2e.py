import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path("/tmp/models")
needs_models = pytest.mark.skipif(not (MODELS / "silero_vad.onnx").exists(), reason="models not downloaded")


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    d = tmp_path_factory.mktemp("tiny")
    subprocess.run([sys.executable, "-m", "clipfactory.gen_stream", str(ROOT / "tests/fixtures/tiny.json"), "T", str(d)],
                   check=True, cwd=ROOT)
    out = d / "out"
    subprocess.run([sys.executable, "-m", "clipfactory", "run", str(d / "stream.wav"), "--out", str(out), "-k", "2"],
                   check=True, cwd=ROOT)
    return d, out


@needs_models
def test_e2e_writes_outputs(tiny):
    d, out = tiny
    clips = json.loads((out / "clips" / "clips.json").read_text())
    assert 1 <= len(clips) <= 2
    for c in clips:
        for kind in ("wav", "srt", "mp3"):
            assert (out / "clips" / c["files"][kind]).stat().st_size > 0
    page = json.loads((out / "page-data.json").read_text())
    assert page["windows"] and page["segments"]
    assert set(page["timings"]) >= {"vad", "asr", "score", "render"}


@needs_models
def test_e2e_transcript_is_close_to_script(tiny):
    from clipfactory.evaluate import wer
    d, out = tiny
    truth = json.loads((d / "truth.json").read_text())
    tr = json.loads((out / "transcript.json").read_text())
    assert wer(" ".join(l["text"] for l in truth["lines"]), " ".join(s["text"] for s in tr["segments"])) < 0.2


@needs_models
def test_e2e_no_clip_cuts_a_sentence(tiny):
    from clipfactory.evaluate import boundary_violations
    d, out = tiny
    truth = json.loads((d / "truth.json").read_text())
    clips = json.loads((out / "clips" / "clips.json").read_text())
    assert boundary_violations(clips, truth["sentences"]) == 0


@needs_models
def test_e2e_clip_wav_duration_matches(tiny):
    import soundfile as sf
    d, out = tiny
    for c in json.loads((out / "clips" / "clips.json").read_text()):
        info = sf.info(out / "clips" / c["files"]["wav"])
        assert abs(info.duration - (c["end"] - c["start"])) < 0.1
