"""A LiveKit agent with one tool for every slot change. Pass any LLM, STT and TTS to AgentSession as usual.
On a handoff, pass the slots on: OtherAgent(old.slots). A caller may talk over a confirmation, so the whole request is read back before anything is booked."""
from livekit.agents import Agent, RunContext, function_tool
from livekit.agents.llm import ToolError
from slots import Slots


def slot_tools(slots: Slots):
    async def change_request(ctx: RunContext, raw_arguments: dict) -> dict:
        a = raw_arguments
        try:
            c = slots.change(a.get("set"), a.get("clear"), a.get("start_over", False), a.get("remove"), turn=ctx.speech_handle.id)
        except ValueError as e:
            raise ToolError(f"Not changed. {e}")
        r = {"request": slots.values}
        if c.say: r["confirm"] = c.say
        elif c.same: r["note"] = f"That was already so: {c.same}. Just say yes."
        else: r["note"] = "Nothing changed. Ask what they meant."
        if slots.earlier: r["earlier"] = slots.earlier
        if c.unknown: r["not_slots"] = c.unknown
        return r

    async def undo_change() -> dict:
        """The caller says their last change was wrong. Takes back everything from that turn."""
        said = slots.undo()
        return {"request": slots.values, **({"confirm": said} if said else {"note": "There is nothing to undo."})}

    return [function_tool(change_request, raw_schema=slots.tool_schema()), function_tool(undo_change)]


def booking() -> Slots:
    def words(k, v):
        return {"day": f"on {v}", "time": f"at {v}", "people": f"for {v}", "area": f"near {v}", "ruled_out": f"not {' or '.join(v) if isinstance(v, list) else v}"}[k]
    s = {"type": "string"}
    return Slots({"day": s, "time": {"type": "string", "description": "24-hour HH:MM"}, "people": {"type": "integer", "minimum": 1}, "area": s, "ruled_out": {"type": "array", "items": s}},
                 words, frozenset({"ruled_out"}), lambda v: "Tables are for up to 8, so ask if a smaller group works." if v.get("people", 1) > 8 else None)


class BookingAgent(Agent):
    def __init__(self, slots: Slots | None = None):
        self.slots = slots or booking()
        super().__init__(instructions="You take table requests by phone. When the caller asks for or changes something, call change_request once with all of it, then say its confirm text back in one short sentence. "
                         "Follow a note, but never read it out. Before you finish, read the whole request back and wait for a yes.", tools=slot_tools(self.slots))
