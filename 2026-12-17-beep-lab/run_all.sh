#!/bin/bash
# Rebuild every result the page reads (about 15 min on 4 cores). Corpora must exist (see README).
set -e; cd "$(dirname "$0")"
for s in dev heldout heldout2 heldoutB heldout2B; do python3 -I eval_beep.py $s $([ $s = dev ] && echo --neg) > results/beep_${s}_v33.json & done; wait
python3 -I eval_classify.py dev heldout heldout2 heldoutB heldout2B &
python3 -I eval_stages.py dev & python3 -I eval_stages.py heldout &
python3 -I eval_stt_noise.py dev & python3 -I eval_stt_noise.py heldout & wait
python3 -I eval_policies.py 16 dev & python3 -I eval_policies.py 12 heldout & python3 -I eval_policies.py 12 heldoutB &
python3 -I eval_pareto.py dev 12 & wait
python3 -I eval_pareto.py heldout 12 & python3 -I eval_asterisk_agc.py 80 & python3 -I eval_policies.py 8 dev 6 & python3 -I eval_policies.py 6 heldout 6 & wait
python3 -I eval_cutoff.py dev 8 & python3 -I eval_cutoff.py heldout 6 & wait
python3 -I eval_restart.py
python3 -I eval_echo2.py
python3 -I eval_refsub.py dev
python3 -I eval_refsub.py fresh 2.0   # over=2.0 chosen on dev
python3 -I eval_refsub.py hard
python3 -I eval_refsub.py stream
python3 -I eval_refsub.py streamfresh
python3 -I eval_refsub.py hardstream
python3 -I make_results.py
python3 -I build_page.py
