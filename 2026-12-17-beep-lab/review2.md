# Beep Lab: second review

**Verdict:** H2, H4, M2, M4 and M5 are fixed, and held-out 3 is a real improvement. Not quotable yet: "all sources" leaves SIT out, the cutoff eval repeats M3, and some prose disagrees with the data.

**Status:** H1 partly (SIT left out, negatives rate missing). H2 fixed. H3 mostly ("the honest numbers" remains). H4 fixed. M1 partly (latch added; evals still score offline `detect()`). M2 fixed. M3 not fixed (16/12 and 8/6 distinct calls, disclosed). M4 fixed. M5 fixed. M6 partly (the 55% average is still the headline). M7 partly (3, 6, 8-10). M8 mostly.

## High

1. **"All sources" leaves SIT out.** `eval_beep.py:41` drops `sit_tone` (137 triggers, `test_heldout3.beep.false_triggers_by_source`), which would make it about 41 per 10 min. The negatives give 19.2 (`negatives_v2.per_10min`). In README, change "(6.5 per 10 min over all sources)" to "(6.5 per 10 min from non-SIT sources, 19.2 on the beep-free negatives)". In `testT`, change "every source" to "every non-SIT source". In Limits, change "several per 10 min" to "about 19 per 10 min on the negatives".
2. **The cutoff eval has 8 dev and 6 held-out distinct calls.** `eval_cutoff.py:33` reuses call k at every gap, but `wilson()` counts N=104/78 as independent. It covers validation splits only, assumes perfect echo cancellation and adds no endpointing delay. In README, change "The cost that matters is talking over the beep, not dead air." to "On 8 dev / 6 validation calls, with no echo and no endpointing delay, talking over the beep cost more than dead air." Add this to `cutNote`, and drop the intervals or count each call once.

## Medium

3. **The probe baseline doesn't match.** `probe_fmin_dev.json[0]` gives 58/60 and 0.75. `beep.dev` gives 59/60 and 0.50, from another render. Change "from 0.75 to 6" to "from 0.75 (this render; results.json reads 0.50) to 6".
4. **"Lost" includes clipped calls in its denominator** (`eval_cutoff.py:39`): 9.6% of all calls is 38% of the unclipped ones. In `cutNote`, change "on a call where it did not talk over the beep" to "as a share of all beep calls".
5. **Overstatements:**
   - Delete "(an LLM would not)" from README and `testT`; no LLM was run.
   - In the summary, change "on this line" to "on this simulated line (its gain control puts the noise floor at the threshold; without it 75% are right)".
   - In the summary, add "averaged over gaps drawn evenly from 0-3 s, an assumption" after "55%".
   - In `beepNote`, change "the honest numbers" to "fresh draws of the validation shapes".
6. **Version labels:** `testT` says "frozen v3.3", `beeps()` says "v3.3 (in use)" and the files are `beep_*_v33.json`, while README says v3.4. Use one name.
7. **`run_all.sh`** calls 7 eval scripts that are missing and never scores heldout3. Fix README's "every result".

## Low

8. Page "about 60 microseconds" and README "~60 us" vs `us_per_frame` of 78.9 to 88.0. Change to "about 80".
9. Limits "(6 in the 0-6 s sweep)": dev is 8. Change to "8 dev / 6 held-out".
10. `hardNote` "33% ... 66%" vs README "34% -> 68%". README "~30 min" vs `run_all.sh` "about 15 min".
11. In `eval_cutoff.py`, an all-clipped policy writes `NaN` (invalid JSON, would break the page). Write `None`.
12. `pareto()` ignores the Calls buttons. Its restart dead air is a median of per-gap medians, and a null would plot at x=0. Guard it.
13. The probe uses 300-345 Hz sines, but the held-out 3 "low" shape spans 330-400 Hz. 280 Hz gives the same result as 300 Hz, probably because of the band-pass. Say so.
