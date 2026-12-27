"""What reaches your function when a model sends malformed tool arguments? LiveKit Agents, typed tool against raw-schema tool.
python voice/bad_args.py  (no keys, no model, no network)"""
import asyncio, logging, livekit.agents
from typing import Annotated, Literal
from pydantic import Field
from livekit.agents import function_tool
from livekit.agents.llm import ToolError
from livekit.agents.llm.utils import prepare_function_arguments
logging.disable(logging.CRITICAL)
@function_tool
async def typed(people: int, confirmed: bool, areas: list[str]):
    """Book."""
@function_tool
async def strict(people: Annotated[int, Field(ge=1, le=12, strict=True)], confirmed: Annotated[bool, Field(strict=True)], areas: list[str]):
    """Book."""
async def raw(raw_arguments: dict): pass
raw = function_tool(raw, raw_schema={"name": "raw", "description": "Book.", "parameters": {"type": "object", "additionalProperties": False, "required": ["people", "confirmed", "areas"], "properties": {
    "people": {"type": "integer", "minimum": 1, "maximum": 12}, "confirmed": {"type": "boolean"}, "areas": {"type": "array", "items": {"type": "string"}}}}})
CASES = [("good", '{"people":4,"confirmed":false,"areas":["bar"]}'), ("\"false\" as text", '{"people":4,"confirmed":"false","areas":[]}'), ("\"4\" as text", '{"people":"4","confirmed":false,"areas":[]}'),
    ("\"four\"", '{"people":"four","confirmed":false,"areas":[]}'), ("4.0", '{"people":4.0,"confirmed":false,"areas":[]}'), ("40 people, over the maximum", '{"people":40,"confirmed":false,"areas":[]}'), ("text for a list", '{"people":4,"confirmed":false,"areas":"bar"}'), ("null for yes/no", '{"people":4,"confirmed":null,"areas":[]}'),
    ("field missing", '{"people":4,"areas":[]}'), ("invented field", '{"people":4,"confirmed":false,"areas":[],"vip":true}'), ("cut off mid-number (12 was coming)", '{"confirmed":false,"areas":[],"people":1'),
    ("cut off mid-word", '{"people":4,"confirmed":true,"areas":["roof","ba'), ("trailing comma", '{"people":4,"confirmed":false,"areas":[],}'), ("not JSON", 'book four'), ("empty", '')]
def reach(f, a):
    try: args, kw = prepare_function_arguments(fnc=f, json_arguments=a)
    except ToolError as e: return "refused"
    except Exception as e: return f"error {type(e).__name__}"
    v = kw.get("raw_arguments", kw) if kw else args[0] if len(args) == 1 else dict(zip(("people", "confirmed", "areas"), args))
    return repr(v)
if __name__ == "__main__":
    print("livekit-agents", livekit.agents.__version__)
    for name, a in CASES: print(f"\n{name}: {a}\n  typed  {reach(typed, a)}\n  strict {reach(strict, a)}\n  raw    {reach(raw, a)}")
