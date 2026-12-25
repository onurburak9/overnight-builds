"""handoff_check.py on LiveKit's own medical_office_triage example, its agents loaded unchanged.

    git clone --depth 1 https://github.com/livekit-examples/python-agents-examples.git
    python check_livekit_triage.py python-agents-examples/complex-agents/medical_office_triage

Only the hosted speech and model plugins and the prompt files are stubbed: handoff_check replaces what they do.
"""
import json, os, sys, types, warnings

import livekit.plugins
from livekit.agents import NOT_GIVEN

from handoff_check import run_all

SPEAKS = ("", "Sure, I can help you with that right now. ")


def example(folder: str):
    warnings.simplefilter("ignore")
    os.environ.update(LIVEKIT_API_KEY="none", LIVEKIT_API_SECRET="none" * 8, LIVEKIT_URL="ws://none")  # the example names hosted models; nothing connects
    for name, cls in dict(cartesia="TTS", deepgram="STT", openai="LLM").items():
        stub = types.ModuleType(name)
        setattr(stub, cls, lambda **kw: NOT_GIVEN)
        setattr(livekit.plugins, name, stub)
        sys.modules[f"livekit.plugins.{name}"] = stub
    for name, attr in dict(utils="load_prompt", dotenv="load_dotenv").items():
        sys.modules[name] = types.ModuleType(name)
        setattr(sys.modules[name], attr, lambda *a: "prompt")
    sys.path.insert(0, folder)
    import triage
    return triage


if __name__ == "__main__":
    T = example(sys.argv[1])

    def userdata():
        d = T.UserData()
        d.personas.update(support=T.SupportAgent(), billing=T.BillingAgent())
        return d
    out = []
    for says in SPEAKS:
        for r in run_all(T.TriageAgent, "transfer_to_billing", says=says, make_userdata=userdata):
            out.append(dict(r, says=says, agent=type(r["agent"]).__name__))
            print(f"model says {says!r:48} caller speaks {r['at']}: ends with {out[-1]['agent']}")
    json.dump(out, open("check_livekit_triage.json", "w"), indent=1)
