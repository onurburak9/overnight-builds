"""Frozen edit task suite: 25 tasks in 5 groups on real source files (Python stdlib 3.13,
omp's own TypeScript, a vim Makefile). Each task has a plain-English instruction and an
exact expected file, built by a transform on the original. Edit agents see the instruction and
the numbered file only, never this module.

Groups:
  rep   repeated snippets: the text to change also appears elsewhere
  multi several separate edit sites in one file
  ws    whitespace-sensitive: indentation, tabs, blank lines
  long  long files (600+ lines), edit far down
  edge  off-by-one traps: block ends, first/last line, exact ranges
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

FILES = Path(__file__).parent / "files"


def nth_replace(text: str, old: str, new: str, n: int = 1, expect: int | None = None) -> str:
    """Replace the n-th (1-based) occurrence of `old`. `expect` asserts the total count."""
    count = text.count(old)
    if expect is not None:
        assert count == expect, (old, count, expect)
    assert count >= n, (old, count, n)
    idx = -1
    for _ in range(n):
        idx = text.index(old, idx + 1)
    return text[:idx] + new + text[idx + len(old):]


def once(text: str, old: str, new: str) -> str:
    return nth_replace(text, old, new, 1, expect=1)


@dataclass(frozen=True)
class Task:
    id: str
    group: str
    file: str
    instruction: str
    transform: Callable[[str], str]

    def original(self) -> str:
        return (FILES / self.file).read_text()

    def expected(self) -> str:
        return self.transform(self.original())


def _t_rep1(t):  # second `return lo` in bisect.py (bisect_left)
    return nth_replace(t, "    return lo\n", "    return lo  # leftmost insertion point\n", 2, expect=2)


def _t_rep2(t):  # the `else:` branch with key in bisect_right only
    blk = "            if x < key(a[mid]):\n"
    return nth_replace(t, blk, "            if x < key(a[mid]):  # keyed compare\n", 1, expect=1)


def _t_rep3(t):  # colorsys: hsv_to_rgb's `return v, v, v` (only one) vs hls `return l, l, l`
    return nth_replace(t, "        return v, p, q\n", "        return v, p, q  # i == 5\n", 1, expect=1)


def _t_rep4(t):  # bisect: `if lo < 0:` appears 4 times; change the third (insort_left's? no: order)
    old = "    if lo < 0:\n        raise ValueError('lo must be non-negative')\n"
    return nth_replace(t, old, "    if lo < 0:\n        raise ValueError(f'lo must be non-negative, got {lo}')\n", 2, expect=2)


def _t_rep5(t):  # calendar: the second `formatweekday` docstring (HTMLCalendar's)
    return once(t, '        Return a weekday name as a table header.\n',
                '        Return a weekday name as a <th> table header cell.\n')


def _t_multi1(t):  # colorsys _v: rename hue -> h_ in _v only
    start = t.index("def _v(m1, m2, hue):")
    end = t.index("\n\n", start)
    body = t[start:end].replace("hue", "h_")
    return t[:start] + body + t[end:]


def _t_multi2(t):  # normalize.ts: three edits in different functions
    t = once(t, '\tif (lfIndex === -1 || crlfIndex === -1) return "\\n";\n',
             '\tif (lfIndex === -1 || crlfIndex === -1) {\n\t\treturn "\\n";\n\t}\n')
    t = once(t, '\tif (codePoint === 0x2260) return "!=";\n', '\tif (codePoint === 0x2260) return "!==";\n')
    t = once(t, "export function normalizeUnicode(value: string): string {\n",
             "/** Trim, then map look-alike Unicode punctuation to ASCII. */\nexport function normalizeUnicode(value: string): string {\n")
    return t


def _t_multi3(t):  # heapq: add comments at two separate places in nlargest
    t = once(t, "    # Short-cut for n==1 is to use max()\n    if n == 1:\n        it = iter(iterable)\n        sentinel = object()\n        result = max(",
             "    # Short-cut for n==1 is to use max()\n    if n == 1:\n        it = iter(iterable)\n        sentinel = object()  # marks an empty iterable\n        result = max(")
    t = once(t, "        order = -n\n        _heapreplace = heapreplace\n",
             "        order = -n  # ties keep input order\n        _heapreplace = heapreplace\n")
    return t


def _t_multi4(t):  # fnmatch: delete every line that is exactly a blank line inside translate? simpler: two renames
    t = t.replace("def fnmatchcase(name, pat):", "def fnmatchcase(name, pat):  # no normcase", 1)
    assert t.count("  # no normcase") == 1
    return once(t, "def filter(names, pat):", "def filter(names, pat):  # returns a list")


def _t_multi5(t):  # bisect: change both `hi = len(a)` in bisect_right and bisect_left (lines 37, 90), not insort
    assert t.count("        hi = len(a)\n") == 2
    return t.replace("        hi = len(a)\n", "        hi = len(a)  # search to the end\n")


def _t_ws1(t):  # wrap colorsys.rgb_to_yiq body in a try? -> indent change: add guard and indent 3 lines
    old = ("def rgb_to_yiq(r, g, b):\n"
           "    y = 0.30*r + 0.59*g + 0.11*b\n"
           "    i = 0.74*(r-y) - 0.27*(b-y)\n"
           "    q = 0.48*(r-y) + 0.41*(b-y)\n"
           "    return (y, i, q)\n")
    new = ("def rgb_to_yiq(r, g, b):\n"
           "    if r == g == b:\n"
           "        return (r, 0.0, 0.0)\n"
           "    else:\n"
           "        y = 0.30*r + 0.59*g + 0.11*b\n"
           "        i = 0.74*(r-y) - 0.27*(b-y)\n"
           "        q = 0.48*(r-y) + 0.41*(b-y)\n"
           "        return (y, i, q)\n")
    return once(t, old, new)


def _t_ws2(t):  # Makefile: add a clean target, recipe must use a TAB
    return t + "\nclean:\n\trm -f maze mazeclean\n"


def _t_ws3(t):  # Makefile: change the first recipe line's flags, keep the tab
    return once(t, "\tcc -o maze mazeansi.c\n", "\tcc -O2 -o maze mazeansi.c\n")


def _t_ws4(t):  # normalize.ts (tabs): add a line inside stripBom before return, tab-indented
    old = '\treturn content.startsWith("\\uFEFF")'
    return once(t, old, '\tif (content.length === 0) return { bom: "", text: "" };\n' + old)


def _t_ws5(t):  # bisect: dedent nothing; remove the two blank lines between insort_right and bisect_right? keep one
    old = "    a.insert(lo, x)\n\n\ndef bisect_right("
    assert t.count(old) == 1, t.count(old)
    return t.replace(old, "    a.insert(lo, x)\n\ndef bisect_right(")


def _t_long1(t):  # calendar: timegm, change the docstring
    return once(t, '    """Unrelated but handy function to calculate Unix timestamp from GMT."""\n',
                '    """Return the Unix timestamp for a UTC time tuple (inverse of time.gmtime)."""\n')


def _t_long2(t):  # calendar: HTMLCalendar.formatweek: add a class attribute to <tr>
    return once(t, "        s = ''.join(self.formatday(d, wd) for (d, wd) in theweek)\n        return '<tr>%s</tr>' % s\n",
                "        s = ''.join(self.formatday(d, wd) for (d, wd) in theweek)\n        return '<tr class=\"week\">%s</tr>' % s\n")


def _t_long3(t):  # heapq: _siftup_max, replace a comment line
    return once(t, "        # Move the larger child up.\n", "        # Move the larger child up one level.\n")


def _t_long4(t):  # heapq: insert a line after `result.sort(reverse=True)` in nlargest (key is None branch)
    old = "        result.sort(reverse=True)\n        return [elem for (elem, order) in result]\n"
    return once(t, old, "        result.sort(reverse=True)\n        # drop the order tie-breakers\n        return [elem for (elem, order) in result]\n")


def _t_long5(t):  # calendar: rename EPOCH constant uses (3 sites near line 685-692)
    t = once(t, "EPOCH = 1970\n_EPOCH_ORD = datetime.date(EPOCH, 1, 1).toordinal()\n",
             "EPOCH_YEAR = 1970\n_EPOCH_ORD = datetime.date(EPOCH_YEAR, 1, 1).toordinal()\n")
    return t


def _t_edge1(t):  # bisect: append a line after the very last line
    return t + "\n# end of bisect.py\n"


def _t_edge2(t):  # bisect: insert a comment as the new first line
    return "# Bisection algorithms (vendored copy)\n" + t


def _t_edge3(t):  # colorsys: delete the whole _v helper's last return line? -> delete exactly hls_to_rgb's
    # `if s == 0.0:` guard (2 lines), keep the rest
    old = "def hls_to_rgb(h, l, s):\n    if s == 0.0:\n        return l, l, l\n    if l <= 0.5:"
    return once(t, old, "def hls_to_rgb(h, l, s):\n    if l <= 0.5:")


def _t_edge4(t):  # normalize.ts: insert a new function right after the closing brace of stripBom
    old = '\treturn content.startsWith("\\uFEFF") ? { bom: "\\uFEFF", text: content.slice(1) } : { bom: "", text: content };\n}\n'
    add = ('\n/** True when the text holds a UTF-8 BOM. */\n'
           'export function hasBom(content: string): boolean {\n\treturn content.startsWith("\\uFEFF");\n}\n')
    return once(t, old, old + add)


def _t_edge5(t):  # calendar formatweekday (TextCalendar): replace the if/else (4 lines) with one line
    old = ("        if width >= 9:\n"
           "            names = day_name\n"
           "        else:\n"
           "            names = day_abbr\n"
           "        return names[day][:width].center(width)\n")
    return once(t, old, "        names = day_name if width >= 9 else day_abbr\n        return names[day][:width].center(width)\n")


TASKS = [
    Task("rep1", "rep", "bisect.py", "In bisect_left (not bisect_right), add the comment `  # leftmost insertion point` at the end of its final `return lo` line.", _t_rep1),
    Task("rep2", "rep", "bisect.py", "In bisect_right only, add `  # keyed compare` at the end of the line `if x < key(a[mid]):`.", _t_rep2),
    Task("rep3", "rep", "colorsys.py", "In hsv_to_rgb, add `  # i == 5` at the end of the line `return v, p, q`.", _t_rep3),
    Task("rep4", "rep", "bisect.py", "In bisect_left only (the last function in the file that checks lo), change `raise ValueError('lo must be non-negative')` to `raise ValueError(f'lo must be non-negative, got {lo}')`.", _t_rep4),
    Task("rep5", "rep", "calendar.py", "In HTMLCalendar.formatweekday, change the docstring line `Return a weekday name as a table header.` to `Return a weekday name as a <th> table header cell.`", _t_rep5),
    Task("multi1", "multi", "colorsys.py", "In the helper `_v` only, rename the parameter `hue` to `h_` everywhere it is used inside that function.", _t_multi1),
    Task("multi2", "multi", "normalize.ts", "Make three edits: (1) in detectLineEnding, turn `if (lfIndex === -1 || crlfIndex === -1) return \"\\n\";` into a braced block with the return on its own line, tab-indented like the rest of the file; (2) in replaceUnicodeCharacter change the returned string for 0x2260 from \"!=\" to \"!==\"; (3) add the doc comment `/** Trim, then map look-alike Unicode punctuation to ASCII. */` on its own line directly above `export function normalizeUnicode`.", _t_multi2),
    Task("multi3", "multi", "heapq.py", "In nlargest: add `  # marks an empty iterable` at the end of the line `sentinel = object()`, and, in the `key is None` branch only, add `  # ties keep input order` at the end of the line `order = -n` (8-space indent; the 4-space one further down stays as it is).", _t_multi3),
    Task("multi4", "multi", "fnmatch.py", "Add `  # no normcase` at the end of the `def fnmatchcase(name, pat):` line and `  # returns a list` at the end of the `def filter(names, pat):` line.", _t_multi4),
    Task("multi5", "multi", "bisect.py", "In bisect_right and bisect_left (the two functions that contain `hi = len(a)` at 8-space indent), add `  # search to the end` at the end of that line. Leave insort_right and insort_left alone.", _t_multi5),
    Task("ws1", "ws", "colorsys.py", "In rgb_to_yiq, add an early case: if `r == g == b`, return `(r, 0.0, 0.0)`. Write it as `if r == g == b:` / `return (r, 0.0, 0.0)` / `else:` and move the existing four body lines into the else branch, indented one more level (4 spaces).", _t_ws1),
    Task("ws2", "ws", "maze.mk", "Append a `clean` target at the end of the file, after one blank line: the line `clean:` followed by a recipe line that is a TAB then `rm -f maze mazeclean`.", _t_ws2),
    Task("ws3", "ws", "maze.mk", "Change the recipe of the `maze` target from `cc -o maze mazeansi.c` to `cc -O2 -o maze mazeansi.c`, keeping its leading TAB.", _t_ws3),
    Task("ws4", "ws", "normalize.ts", "In stripBom, add the line `if (content.length === 0) return { bom: \"\", text: \"\" };` as the first line of the body, indented with one TAB like the existing return.", _t_ws4),
    Task("ws5", "ws", "bisect.py", "Between the end of insort_right and `def bisect_right(` there are two blank lines; make it exactly one blank line. Change nothing else.", _t_ws5),
    Task("long1", "long", "calendar.py", "Change the docstring of timegm to `\"\"\"Return the Unix timestamp for a UTC time tuple (inverse of time.gmtime).\"\"\"`.", _t_long1),
    Task("long2", "long", "calendar.py", "In HTMLCalendar.formatweek, make the returned row `<tr class=\"week\">%s</tr>` instead of `<tr>%s</tr>`.", _t_long2),
    Task("long3", "long", "heapq.py", "In _siftup_max, change the comment `# Move the larger child up.` to `# Move the larger child up one level.`", _t_long3),
    Task("long4", "long", "heapq.py", "In nlargest's `key is None` branch, insert the comment line `# drop the order tie-breakers` (8-space indent) between `result.sort(reverse=True)` and the `return [elem for (elem, order) in result]` that follows it.", _t_long4),
    Task("long5", "long", "calendar.py", "Rename the module constant `EPOCH` to `EPOCH_YEAR`: its definition line and its use on the `_EPOCH_ORD = ...` line. Do not touch `_EPOCH_ORD` itself.", _t_long5),
    Task("edge1", "edge", "bisect.py", "Append, after the last line of the file, one blank line and then the line `# end of bisect.py`.", _t_edge1),
    Task("edge2", "edge", "bisect.py", "Insert `# Bisection algorithms (vendored copy)` as a new first line, above everything else.", _t_edge2),
    Task("edge3", "edge", "colorsys.py", "In hls_to_rgb, delete the `if s == 0.0:` guard and its `return l, l, l` line. Keep everything else.", _t_edge3),
    Task("edge4", "edge", "normalize.ts", "Right after the closing brace of stripBom, add one blank line and then this function (tab indent):\n/** True when the text holds a UTF-8 BOM. */\nexport function hasBom(content: string): boolean {\n\treturn content.startsWith(\"\\uFEFF\");\n}", _t_edge4),
    Task("edge5", "edge", "calendar.py", "In TextCalendar.formatweekday (the method with a `width` argument and a docstring), replace the four-line if/else that picks `names` with the single line `names = day_name if width >= 9 else day_abbr` (8-space indent). Keep the return line.", _t_edge5),
]

BY_ID = {t.id: t for t in TASKS}
