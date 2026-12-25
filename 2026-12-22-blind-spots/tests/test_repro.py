import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from handoff_repro import Desk, FixedDesk, call

def test_repro():
    async def go(): return await asyncio.gather(call(Desk, False), call(Desk, True), call(FixedDesk, True))
    assert [r.split()[0] for r in asyncio.run(go())] == ["Billing", "Desk", "Billing"]
