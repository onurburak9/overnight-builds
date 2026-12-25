"""LiveKit round r6 (Dec 20, 2:17 run): 6 tool-call edits on a third real LiveKit Agents file,
livekit-agents/livekit/agents/voice/generation.py (1,615 lines, Apache-2.0, commit 35ad2fe of
github.com/livekit/agents). Two traps: the unknown-tool `extra=` line occurs twice, and the
`"function"`/`"speech_id"` pair occurs three times. Agents see the instruction and the numbered
file only."""
from __future__ import annotations

from tasks import Task, once, nth_replace

F = "generation.py"
_PAIR = ('                        "function": fnc_call.name,\n'
         '                        "speech_id": speech_handle.id,\n')


def _g1(t):  # 1st of 2 identical extra= lines (the unknown-tool warning)
    old = '                    extra={"function": fnc_call.name, "speech_id": speech_handle.id},\n'
    t2 = t.replace('"ignoring call to an unknown tool",\n' + old,
                   '"ignoring call to an unknown tool",\n'
                   '                    extra={"function": fnc_call.name, "speech_id": speech_handle.id, "tool_choice": tool_choice},\n')
    assert t2.count('"tool_choice": tool_choice}') == 1
    return t2


def _g2(t):  # 1st of 3 identical two-line pairs (the tool_choice == "none" error)
    return nth_replace(t, _PAIR, _PAIR + '                        "tool_choice": tool_choice,\n', 1, expect=3)


def _g3(t):
    return once(t, "    return tts_data.synthesis_started_at - llm_data.started_at\n",
                "    return max(0.0, tts_data.synthesis_started_at - llm_data.started_at)\n")


def _g4(t):
    return once(t, "the agent handoff was interrupted and did not happen",
                "the agent handoff was interrupted, so it did not happen")


def _g5(t):
    old = '        description = get_raw_function_info(tool).raw_schema.get("description")\n'
    return once(t, old, "        # a raw tool keeps its description inside its JSON schema\n" + old)


def _g6(t):
    return once(t, '"They heard none of that reply."', '"They heard none of that reply yet."')


TASKS_LKG = [
    Task("lkg1", "lkg", F, "In `_execute_tools_task`, in the warning logged for `\"ignoring call to an unknown tool\"`, add `\"tool_choice\": tool_choice` as a third key at the end of the one-line `extra={...}` dict, on the same line. The identical `extra=` line elsewhere in the file stays as it is.", _g1),
    Task("lkg2", "lkg", F, "In `_execute_tools_task`, in the error logged for `\"received a tool call with tool_choice set to 'none', ignoring\"`, add the line `\"tool_choice\": tool_choice,` to its `extra` dict, directly after `\"speech_id\": speech_handle.id,`, at the same indentation. Other `extra` dicts with the same keys stay unchanged.", _g2),
    Task("lkg3", "lkg", F, "In `_time_to_first_sentence`, make the last return clamp at zero: `return max(0.0, tts_data.synthesis_started_at - llm_data.started_at)`.", _g3),
    Task("lkg4", "lkg", F, "In `_interrupted_tool_output`, change the output text `the agent handoff was interrupted and did not happen` to `the agent handoff was interrupted, so it did not happen`.", _g4),
    Task("lkg5", "lkg", F, "In `_tool_description`, add the comment line `# a raw tool keeps its description inside its JSON schema` directly above `description = get_raw_function_info(tool).raw_schema.get(\"description\")`, at the same indentation.", _g5),
    Task("lkg6", "lkg", F, "In `_UnheardResults.note`, change the text `\"They heard none of that reply.\"` to `\"They heard none of that reply yet.\"`.", _g6),
]
BY_ID_LKG = {t.id: t for t in TASKS_LKG}
