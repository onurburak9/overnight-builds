import json
import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from clipfactory import render as R

need = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="ffmpeg missing")


@need
@pytest.mark.parametrize("folder", ["plain", "odd, it's: [dir]"])
def test_vertical_mp4_has_video_audio_and_waveform(tmp_path, folder):
    tmp_path = tmp_path / folder  # v9: an output folder with ' : , [ ] must work (ffmpeg runs in the srt's folder)
    tmp_path.mkdir()
    t = np.arange(16000 * 3) / 16000
    sf.write(tmp_path / "c.wav", (0.1 * np.sin(2 * np.pi * 220 * t) * (t % 1 < 0.6)).astype(np.float32), 16000)
    (tmp_path / "c.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nhello there\n")
    subprocess.run(R.ffmpeg_vertical_cmd(tmp_path / "c.wav", tmp_path / "c.srt", tmp_path / "c.mp4"), check=True, cwd=tmp_path)
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp_path / "c.mp4")],
                                     capture_output=True, check=True).stdout)
    kinds = {s["codec_type"]: s for s in info["streams"]}
    assert set(kinds) == {"video", "audio"}
    assert (kinds["video"]["width"], kinds["video"]["height"]) == (720, 1280)
    # the waveform band (rows 520..760) must have bright teal pixels, not only background
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.3", "-i", str(tmp_path / "c.mp4"), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    img = np.frombuffer(raw, dtype=np.uint8).reshape(1280, 720, 3)
    band = img[520:760]
    assert (band[..., 1] > 150).mean() > 0.01
