"""Slots a caller can change in passing ("make it eight", "skip dinner", "put it back").

The model names only what changes; this merges it, so a slot nobody mentioned can't move, two changes in one turn both survive,
and there is a short sentence to say back. LiveKit doesn't validate raw-schema arguments, so this checks them too.
Slots are flat: an object is replaced whole. No LiveKit import here: see agent.py for the tool.
"""
from __future__ import annotations
import copy
from dataclasses import dataclass, field
from typing import Any, Callable

TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def problem(v: Any, schema: dict) -> str:
    """The few JSON-schema rules slots need: type, enum, minimum, maximum, items. Empty when v is fine."""
    kind = schema.get("type")
    if kind in TYPES and (not isinstance(v, TYPES[kind]) or (isinstance(v, bool) and kind != "boolean")): return f"has to be {kind}, not {v!r}"
    if "enum" in schema and v not in schema["enum"]: return f"has to be one of {schema['enum']}"
    if "minimum" in schema and v < schema["minimum"]: return f"has to be at least {schema['minimum']}"
    if "maximum" in schema and v > schema["maximum"]: return f"has to be at most {schema['maximum']}"
    return next((p for x in v if (p := problem(x, schema["items"]))), "") if kind == "array" and "items" in schema else ""


@dataclass
class Change:
    now: dict[str, Any]          # slots with a new value
    gone: dict[str, Any]         # slots taken back, with the value they had
    unknown: list[str]           # names the model made up
    say: str                     # what to confirm aloud; empty when nothing changed
    same: str                    # what they repeated, when nothing changed


@dataclass
class Slots:
    schema: dict[str, dict]                                   # name -> JSON schema of its value
    phrase: Callable[[str, Any], str]                         # (name, value) -> words, "at 7 PM"
    adds_up: frozenset[str] = frozenset()                     # lists that grow, such as things ruled out
    check: Callable[[dict], str | None] | None = None         # the whole new state -> a problem to tell the model, or None
    values: dict[str, Any] = field(default_factory=dict)
    earlier: dict[str, Any] = field(default_factory=dict)     # the last other value of each slot, so "put it back" finds it
    _past: list[tuple[Any, dict, dict]] = field(default_factory=list)

    def change(self, set: dict | None = None, clear: list[str] | None = None, start_over: bool = False, remove: dict | None = None, turn: Any = None) -> Change:
        """remove takes items out of a list slot. Calls with the same turn are undone together. Raises ValueError, changing nothing, when an argument is wrong or check() objects."""
        given, drop, less = set or {}, clear or [], remove or {}
        for name, x, kind in (("set", given, dict), ("clear", drop, list), ("remove", less, dict), ("start_over", start_over, bool)):
            if not isinstance(x, kind): raise ValueError(f"{name} has to be a {'true or false' if kind is bool else 'list of slot names' if kind is list else 'mapping of slot to value'}.")
        unknown = [k for k in [*given, *drop, *less] if k not in self.schema]
        new = {} if start_over else {k: copy.deepcopy(v) for k, v in self.values.items() if k not in drop}
        for k, items in less.items():
            if k in unknown: continue
            if not isinstance(items, list): raise ValueError(f"remove.{k} has to be a list.")
            if isinstance(new.get(k), list):
                new[k] = [x for x in new[k] if x not in items]
                if not new[k]: del new[k]
        for k, v in given.items():
            if k in unknown: continue
            if v is None or v == []: new.pop(k, None); continue
            if p := problem(v, self.schema[k]): raise ValueError(f"{k} {p}.")
            new[k] = new[k] + [x for x in v if x not in new[k]] if k in self.adds_up and k in new else copy.deepcopy(v)
        if self.check and (p := self.check(new)): raise ValueError(p)
        now = {k: v for k, v in new.items() if self.values.get(k) != v}
        gone = {k: v for k, v in self.values.items() if k not in new}
        say = self._say(self.values, new)                     # before anything is saved: phrase() may fail
        same = "" if say else ", ".join(self.phrase(k, new[k]) for k in given if k in new)
        if now or gone:
            self._past.append((turn, self.values, self.earlier))
            self.earlier = {} if start_over else {**self.earlier, **{k: self.values[k] for k in [*now, *gone] if k in self.values and k not in self.adds_up}}
            self.values = new
        return Change(now, gone, unknown, say, same)

    def undo(self) -> str:
        """Takes back the last change, with every other call of the same caller turn."""
        if not self._past: return ""
        was, turn = self.values, self._past[-1][0]
        while self._past and self._past[-1][0] == turn:
            _, self.values, self.earlier = self._past.pop()
            if turn is None: break
        return self._say(was, self.values)

    def _say(self, was: dict, new: dict) -> str:
        now, back = [], []
        for k, v in new.items():
            if was.get(k) == v: continue
            if k in self.adds_up and k in was:                # say only what joined or left the list
                if add := [x for x in v if x not in was[k]]: now.append(self.phrase(k, add))
                if out := [x for x in was[k] if x not in v]: back.append(self.phrase(k, out))
            else: now.append(self.phrase(k, v))
        back += [self.phrase(k, v) for k, v in was.items() if k not in new]
        return ", ".join(([", ".join(now)] if now else []) + (["no longer " + " or ".join(back)] if back else []))

    def tool_schema(self, name: str = "change_request") -> dict:
        lists = [k for k, s in self.schema.items() if s.get("type") == "array"]
        grow = f" Items set for {', '.join(sorted(self.adds_up))} are added to those already there; use remove to take some out." if self.adds_up else ""
        props = {"set": {"type": "object", "additionalProperties": False, "properties": self.schema},
                 "clear": {"type": "array", "items": {"type": "string", "enum": list(self.schema)}},
                 "start_over": {"type": "boolean"}}
        if lists: props["remove"] = {"type": "object", "additionalProperties": False, "properties": {k: {"type": "array", "items": self.schema[k].get("items", {})} for k in lists}}
        return {"type": "function", "name": name, "parameters": {"type": "object", "additionalProperties": False, "properties": props},
                "description": "Record what the caller just asked for or changed, everything from one turn in one call. Name only what changes: every slot you leave out stays as it is. "
                "Use clear when they take a slot back. To put a slot back, set it to its value under earlier. start_over only for a separate new request." + grow}
