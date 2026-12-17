"""One command for every compared system (3:17 run; the plan promised `bench --all`).

python -m courtside.run_all page      # the page's systems on /tmp/cv_audio (render_all first), into results/streams
python -m courtside.run_all heldout   # the frozen systems on /tmp/cv_heldout (render_heldout first), into results/streams_heldout
Add --jobs N (default 2). Then: python -m courtside.summary "*.json" <folder>.
"""
from __future__ import annotations
import os, subprocess, sys

SN2 = ["--systems", "parakeet_hw", "--hw-score", "1.5", "--parser", "courtside.snap2"]
PRESETS = {
    "page": ("/tmp/cv_audio", "streams", "clean,gym10,gym5,other10,cafe10", [
        SN2 + ["--vad", "ptt_tight", "--guard"], SN2 + ["--vad", "auto_causal", "--guard"], SN2 + ["--vad", "0.7,0.2,3", "--guard"],
        ["--systems", "parakeet_hw", "--hw-score", "1.5", "--parser", "courtside.snap"],
        ["--systems", "parakeet_hw", "--hw-score", "1.5", "--parser", "courtside.parser"],
        ["--systems", "whisper", "--parser", "courtside.snap"], ["--systems", "whisper", "--parser", "courtside.snap", "--vad", "0.7,0.2,3"]]),
    "heldout": ("/tmp/cv_heldout", "streams_heldout", "hclean,hbabble10,hbabble5,htest10", [
        SN2 + ["--vad", "ptt_tight", "--guard"], SN2 + ["--vad", "ptt_human", "--guard"], SN2 + ["--vad", "ptt_human_buf", "--guard"], SN2 + ["--vad", "auto", "--guard"], SN2 + ["--vad", "auto_causal", "--guard"],
        SN2 + ["--vad", "0.7,0.2,3", "--guard"], SN2 + ["--guard"],
        ["--systems", "parakeet_hw", "--hw-score", "1.5", "--parser", "courtside.parser", "--guard"],
        ["--systems", "whisper", "--parser", "courtside.snap"]]),
}


def commands(preset: str, jobs: int = 2):
    aud, folder, conds, runs = PRESETS[preset]
    env = {**os.environ, "CV_AUDIO": aud, "CV_STREAMS": folder}
    return env, [[sys.executable, "-m", "courtside.bench", "--conds", conds, "--jobs", str(jobs)] + r for r in runs]


def main():
    preset = sys.argv[1] if len(sys.argv) > 1 else "heldout"
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 2
    env, cmds = commands(preset, jobs)
    for c in cmds:
        print("+", " ".join(c[1:]), flush=True)
        subprocess.run(c, env=env, check=True)


if __name__ == "__main__":
    main()
