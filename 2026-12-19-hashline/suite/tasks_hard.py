"""Hard round r2: 8 tasks chosen where str_replace and hashline should differ.
argparse.py (2,690 lines) and heapq.py from Python 3.13. Same rules as tasks.py: agents see the
instruction and the numbered file only.

Groups: amb (near-identical blocks), trap (substring and replace_all traps), big (rewrite or
re-indent many lines), far (edit near the end of a 2,690-line file).
"""
from __future__ import annotations

import re

from tasks import Task, once, nth_replace


def _h_amb1(t):
    old = ("    def print_help(self, file=None):\n        if file is None:\n"
           "            file = _sys.stdout\n")
    return once(t, old, old.replace("_sys.stdout", "_sys.stderr"))


def _h_amb2(t):
    old = "        args = {'prog': self.prog, 'message': message}\n"
    return nth_replace(t, old, "        args = {'prog': self.prog, 'message': message, 'level': 'warning'}\n",
                       2, expect=2)


def _h_trap1(t):
    start = t.index("def _siftup(heap, pos):")
    end = t.index("\ndef ", start + 1)
    body = re.sub(r"\bpos\b", "idx", t[start:end])
    return t[:start] + body + t[end:]


NEW_FORMAT_HELP = (
    "    def format_help(self):\n"
    "        formatter = self._get_formatter()\n"
    "        formatter.add_usage(self.usage, self._actions,\n"
    "                            self._mutually_exclusive_groups)\n"
    "        formatter.add_text(self.description)\n"
    "        for group in self._action_groups:\n"
    "            formatter.start_section(group.title)\n"
    "            formatter.add_text(group.description)\n"
    "            formatter.add_arguments(group._group_actions)\n"
    "            formatter.end_section()\n"
    "        formatter.add_text(self.epilog)\n"
    "        return formatter.format_help()\n")


def _h_big1(t):
    start = t.index("    def format_help(self):\n        formatter = self._get_formatter()\n\n        # usage")
    end = t.index("    def _get_formatter(self):", start)
    return t[:start] + NEW_FORMAT_HELP + "\n" + t[end:]


def _h_del1(t):
    old = ("    # =====================\n    # Help-printing methods\n    # =====================\n\n")
    return once(t, old, "")


def _h_multi1(t):
    start = t.index("    def print_usage(self, file=None):")
    head, tail = t[:start], t[start:]
    assert tail.count("_sys.stderr") == 4 and tail.count("_sys.stdout") == 2
    assert head.count("_sys.stdout") == 3
    return head + tail.replace("_sys.stderr", "self._err").replace("_sys.stdout", "self._out")


def _h_ws1(t):
    old_loop_start = t.index("def _siftup(heap, pos):")
    a = t.index("    while childpos < endpos:\n", old_loop_start)
    b = t.index("    # The leaf at pos is empty now.", a)
    loop = t[a:b]
    loop2 = "".join(("    " + ln if ln.strip() else ln) for ln in loop.splitlines(True))
    return t[:a] + "    if endpos > 1:\n" + loop2 + t[b:]


def _h_far1(t):
    old = "    def _get_formatter(self):\n        return self.formatter_class(prog=self.prog)\n"
    add = ("\n    def _get_width(self):\n"
           "        return self._get_formatter()._width\n")
    return once(t, old, old + add)


TASKS_HARD = [
    Task("amb1", "amb", "argparse.py", "In print_help only (not print_usage), change `file = _sys.stdout` to `file = _sys.stderr`.", _h_amb1),
    Task("amb2", "amb", "argparse.py", "In the `_warning` method only (not `error`), change the line `args = {'prog': self.prog, 'message': message}` to `args = {'prog': self.prog, 'message': message, 'level': 'warning'}`.", _h_amb2),
    Task("trap1", "trap", "heapq.py", "In the function `_siftup` only, change every whole-word `pos` to `idx`, in code and comments alike. Names that only contain `pos` (startpos, endpos, childpos, rightpos) stay as they are.", _h_trap1),
    Task("big1", "big", "argparse.py", "Replace the whole `format_help` method of ArgumentParser (from its `def` line through its `return formatter.format_help()` line, keeping the blank line after it) with exactly this code:\n" + NEW_FORMAT_HELP, _h_big1),
    Task("del1", "big", "argparse.py", "Delete the three-line comment banner `# =====================` / `# Help-printing methods` / `# =====================` and the blank line right after it. Leave the other banners alone.", _h_del1),
    Task("multi1", "trap", "argparse.py", "From the `print_usage` method to the end of the file, replace every `_sys.stderr` with `self._err` (four of them) and every `_sys.stdout` with `self._out` (two of them). Do not change `_sys.stdout` anywhere earlier in the file.", _h_multi1),
    Task("ws1", "big", "heapq.py", "In `_siftup` only, wrap the whole `while childpos < endpos:` loop (the while line and every line of its body, up to but not including the comment `# The leaf at pos is empty now.`) in a new `if endpos > 1:` block: add the line `    if endpos > 1:` before the while line and indent every line of the loop by 4 more spaces.", _h_ws1),
    Task("far1", "far", "argparse.py", "Right after the `_get_formatter` method of ArgumentParser (after its return line), add one blank line and then this method:\n    def _get_width(self):\n        return self._get_formatter()._width", _h_far1),
]
BY_ID_HARD = {t.id: t for t in TASKS_HARD}
