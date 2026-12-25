import json, sys
from dataclasses import replace
sys.path.insert(0, sys.argv[1])
from handoff.machine import HARDENED_RETRY, WTT_DEFAULTS
from handoff.sim import Rates, simulate
out = []
for share in (0.0, 1/12, 1/6, 1/4, 1/3):
    total = 0.03
    r = Rates(answer_machine=total * (1 - share), answer_ivr=total * share)
    row = {"ivr_share_of_machine_pickups": round(share, 3)}
    for p in (WTT_DEFAULTS, replace(HARDENED_RETRY, name="hardened, check only", details_after_accept=False, accept_by_keypress=False),
              replace(HARDENED_RETRY, name="hardened, details after a spoken accept", accept_by_keypress=False),
              replace(HARDENED_RETRY, name="hardened, keypress accept, details in first brief", details_after_accept=False),
              HARDENED_RETRY):
        s = simulate(p, 10_000, r)
        row[p.name] = {"leak": round(s["violations"].get("I4", 0), 4),
                       "bridged": round(s["outcomes"].get("bridged", 0), 4)}
    out.append(row); print(json.dumps(row))
json.dump(out, open(sys.argv[1] + "/ivr_sweep.json", "w"), indent=1)
