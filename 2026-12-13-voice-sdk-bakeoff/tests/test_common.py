import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bakeoff"))
import common  # noqa: E402
from common import Delays, ideal_first_audio_ms, overhead, pct, summarize  # noqa: E402


def test_pct_nearest_rank():
    xs = list(range(1, 11))
    assert pct(xs, 50) == 5
    assert pct(xs, 90) == 9
    assert pct(xs, 100) == 10
    assert pct([7], 90) == 7
    with pytest.raises(ValueError):
        pct([], 50)


def test_summarize():
    s = summarize([3.0, 1.0, 2.0])
    assert s == {"n": 3, "median": 2.0, "p90": 3.0, "min": 1.0, "max": 3.0}


def test_ideal_streaming_and_hold():
    d = Delays()
    toks = ["Sunny", " and", " mild", ".", " Highs"]
    assert ideal_first_audio_ms(d, toks, wait_for_sentence=False) == 450.0
    assert ideal_first_audio_ms(d, toks, wait_for_sentence=False, hold_tokens=1) == 470.0


def test_ideal_waits_for_first_sentence_end():
    d = Delays()
    assert ideal_first_audio_ms(d, ["Sunny", " and", " mild", ".", " Highs"], wait_for_sentence=True) == 510.0
    # no punctuation: waits for the last token
    assert ideal_first_audio_ms(d, ["a", " b", " c"], wait_for_sentence=True) == 490.0
    assert ideal_first_audio_ms(d, ["Bye", "!"], wait_for_sentence=True) == 470.0


def test_scaled():
    d = Delays().scaled(0.5)
    assert d.stt == pytest.approx(0.05) and d.tts_ttfb == pytest.approx(0.075)


def test_overhead():
    assert overhead([500.0, 480.5], [470.0, 470.0]) == [30.0, 10.5]
    with pytest.raises(ValueError):
        overhead([1.0], [])


def test_script_shape():
    assert len(common.SCRIPT) == 5
    for text, toks in common.SCRIPT:
        assert text and toks and toks[-1].strip()[-1] in ".!?"


def test_block_network_refuses_outbound():
    common.block_network()
    s = socket.socket()
    try:
        with pytest.raises(common.NetworkBlocked):
            s.connect(("93.184.216.34", 80))
    finally:
        s.close()
    with pytest.raises(common.NetworkBlocked):
        socket.create_connection(("example.com", 443))


def test_chunk_end_index():
    from common import chunk_end_index
    toks = common.SCRIPT[1][1]  # Sunny and mild. Highs near 70.
    assert chunk_end_index(toks, "Sunny and mild.") == 3
    # LiveKit's 20-char merge sends both sentences as one chunk
    assert chunk_end_index(toks, "Sunny and mild. Highs near 70.") == len(toks) - 1
    assert chunk_end_index(toks, "Sunny") == 0


def test_mode_ideal_lookahead_and_merge():
    from common import mode_ideal_ms
    d = Delays()
    toks = common.SCRIPT[1][1]
    # Pipecat SENTENCE: sentence ends at token 3, confirmed one token later (token 4)
    assert mode_ideal_ms(d, toks, "Sunny and mild.", 1, 0.0) == 530.0
    # LiveKit merge: whole reply is the first chunk, no lookahead past the last token
    assert mode_ideal_ms(d, toks, "Sunny and mild. Highs near 70.", 1, 0.0) == 590.0
    # Nothing recorded: fall back to the plain ideal
    assert mode_ideal_ms(d, toks, None, 1, 510.0) == 510.0


def test_write_results_fields(tmp_path):
    import json
    from common import Turn, write_results
    d = Delays()
    runs = [[Turn(index=i, transcript_ms=100.0, llm_first_token_ms=300.0, tts_first_text_ms=380.0,
                  first_audio_ms=540.0, extra={"tts_first_text": "Sunny and mild."}) for i in [1]]]
    ideal = lambda i: ideal_first_audio_ms(d, common.SCRIPT[i][1], wait_for_sentence=True)  # noqa: E731
    r = write_results(str(tmp_path / "x.json"), "t", "0", "p", d, runs, ideal, lookahead_tokens=1)
    assert r["overhead_ms"]["median"] == 30.0
    assert r["mode_wait_ms"]["median"] == 20.0 and r["framework_ms"]["median"] == 10.0
    assert r["stages_ms"]["tts_first_text_ms"]["median"] == 380.0
    assert json.loads((tmp_path / "x.json").read_text())["framework_ms"]["n"] == 1


def test_output_hold_only_when_every_turn_has_it(tmp_path):
    from common import Turn, write_results
    d = Delays()
    ideal = lambda i: 450.0  # noqa: E731
    runs = [[Turn(index=i, first_audio_ms=605.0, extra={"tts_audio_out_ms": 454.0}) for i in range(5)]]
    r = write_results(str(tmp_path / "a.json"), "t", "0", "p", d, runs, ideal)
    assert r["output_hold_ms"]["median"] == 151.0
    runs[0][0].extra = {}
    r = write_results(str(tmp_path / "b.json"), "t", "0", "p", d, runs, ideal)
    assert "output_hold_ms" not in r
