"""Ambiguity round r3 (Dec 20, 12:17 run): 4 tasks on argparse.py where the target line occurs 3 to
5 times word for word, and only the surrounding class, method or branch says which one. Same rules
as tasks.py: agents see the instruction and the numbered file only."""
from __future__ import annotations

from tasks import Task, nth_replace


def _a3(t):  # _AppendConstAction.__call__: 2nd of 3
    return nth_replace(t, "        items = _copy_items(items)\n", "        items = list(items or [])\n", 2, expect=3)


def _a4(t):  # PARSER branch of _get_values: 2nd of 3
    old = "            value = [self._get_value(action, v) for v in arg_strings]\n"
    return nth_replace(t, old, old[:-1] + "  # parser args\n", 2, expect=3)


def _a5(t):  # ArgumentDefaultsHelpFormatter docstring: 4th of 5 (first written as 3rd: a checker bug, fixed after both arms disagreed with it)
    old = "    provided by the class are considered an implementation detail.\n"
    return nth_replace(t, old, "    provided by the class are an implementation detail.\n", 4, expect=5)


def _a6(t):  # _ExtendAction.__call__: 3rd of 3
    old = "        setattr(namespace, self.dest, items)\n"
    return nth_replace(t, old, old[:-1] + "  # extended\n", 3, expect=3)


TASKS_AMB = [
    Task("amb3", "amb", "argparse.py", "In `_AppendConstAction.__call__` only, change the line `items = _copy_items(items)` to `items = list(items or [])`. The same line in the other action classes stays as it is.", _a3),
    Task("amb4", "amb", "argparse.py", "In `_get_values`, in the branch for `action.nargs == PARSER` only, add the comment `  # parser args` at the end of the line `value = [self._get_value(action, v) for v in arg_strings]`. The same line in the other branches stays as it is.", _a4),
    Task("amb5", "amb", "argparse.py", "In the docstring of `ArgumentDefaultsHelpFormatter` only, change `provided by the class are considered an implementation detail.` to `provided by the class are an implementation detail.`. The other formatter classes' docstrings stay as they are.", _a5),
    Task("amb6", "amb", "argparse.py", "In `_ExtendAction.__call__` only, add the comment `  # extended` at the end of the line `setattr(namespace, self.dest, items)`. The same line in the other action classes stays as it is.", _a6),
]
BY_ID_AMB = {t.id: t for t in TASKS_AMB}
