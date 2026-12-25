import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from livekit.agents import AgentSession
from speaks_during_tool import Clinic, Fixed, NoLLM, slots_after, speak_during

def test_a_quiet_caller_hides_the_fault():
    assert asyncio.run(slots_after(Clinic(0.5), None))

def test_state_saved_in_the_reply_is_lost():
    assert asyncio.run(slots_after(Clinic(0.8), 0.3)) == []

def test_state_saved_in_the_tool_survives():
    assert asyncio.run(slots_after(Fixed(0.8), 0.3)) == ["13:00", "16:15"]

def test_the_result_still_reaches_the_history():
    """So a language model that reads the history can still use it; code that waits for the reply can't."""
    async def go():
        s = AgentSession(llm=NoLLM()); await s.start(Clinic(0.8))
        await speak_during(s, "Friday, please.", "Okay, I'll wait.", 0.3, settle=1.5)
        kinds = [i.type for i in s.history.items]; await s.aclose(); return kinds
    assert "function_call_output" in asyncio.run(go())
