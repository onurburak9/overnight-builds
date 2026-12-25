import re
from beeplab import classify, scripts

def _dev_text():
    return " ".join(p for cat in scripts.DEV.values() for sc in cat for p in sc)

def test_every_keyword_appears_in_dev_scripts():
    dev = _dev_text().replace("{n}", "Sam")
    for alt in classify.VM_ALTS + classify.UNAV_ALTS:
        assert re.search(alt, dev, re.I), alt

def test_v1_held_out_phrases_not_in_default_rules():
    for ph in ["I'm away at the moment.", "Nobody is available to take your call.",
               "All circuits are busy now.", "The number you are trying to reach is no longer in service."]:
        assert not classify.UNAV.search(ph) and not classify.VM.search(ph), ph
