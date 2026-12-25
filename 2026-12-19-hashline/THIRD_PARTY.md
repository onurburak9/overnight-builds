# Files from other projects

The edit tasks run on real source files, so this folder holds copies of them. The licence texts are in LICENSES/.

| Files | From | Licence |
| --- | --- | --- |
| suite/files/audio_recognition.py, generation.py, agent_activity.py | livekit/agents, commit 35ad2fe, `voice/` | Apache-2.0, Copyright 2023 LiveKit, Inc. |
| loop/expected_lk_teammate.py, loop/expected_lkm3.py | the same files, **changed** by the edit tasks | Apache-2.0 |
| suite/files/argparse.py, bisect.py, calendar.py, colorsys.py, fnmatch.py, heapq.py, shlex.py | Python 3.13 standard library | PSF licence |
| loop/expected_argparse.py, expected_tm_argparse.py, expected_colorsys.py, loop/strict/colorsys.py, loop/rebase/colorsys.py | the same files, **changed** by the edit tasks | PSF licence |
| suite/files/normalize.ts, settings.ts | can1357/oh-my-pi (commit d2bc257 was read) | MIT |
| suite/files/maze.mk | the Makefile of Vim's maze macros | Vim licence |

The hashline format, the stream rules and the advisor idea come from oh-my-pi (MIT). The Python here was written for this
folder after reading that project. The prompts and payloads in runs/ and loop/ quote lines from the files above.
