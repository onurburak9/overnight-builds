"""Hashline edits for Claude Code: a port of oh-my-pi's line-anchored edit format.

A file is shown as a header `[PATH#TAG]` (TAG = 4-hex hash of the whole file) and numbered rows
`N:line`. An edit names line numbers instead of retyping old text:

    [src/app.py#1a2b]
    PUT 3.=4:
    +new line 3
    +new line 4
    PUT <10:
    +inserted before old line 10
    PUT >12:
    +inserted after old line 12
    PUT >$:
    +appended at end of file
    CUT 20.=22

All line numbers refer to the file as it was read (the tagged snapshot). Ops in one section may
not overlap. Two modes for a file that changed since it was read:

- strict: any tag change refuses the edit (StaleTag).
- rebase: the stored snapshot is diffed against the current file; the edit is moved to the new
  line numbers when every line it touches (and the anchor of an insert) is unchanged, and refused
  (StaleTarget) when a touched line itself changed or vanished.

Subset of omp's format: no syntax-block ops (`N*`), no `@name` registers, no REM/MV.
Stdlib only.
"""
from __future__ import annotations

import bisect
import difflib
import hashlib
import os
import re
from dataclasses import dataclass, field

__all__ = [
    "HashlineError", "ParseError", "StaleTag", "StaleTarget", "RangeError", "OverlapError",
    "file_tag", "read_view", "parse_patch", "apply_ops", "Store", "Op", "Section",
]


class HashlineError(Exception):
    kind = "error"


class ParseError(HashlineError):
    kind = "parse"


class StaleTag(HashlineError):
    kind = "stale_tag"


class StaleTarget(HashlineError):
    kind = "stale_target"


class RangeError(HashlineError):
    kind = "range"


class OverlapError(HashlineError):
    kind = "overlap"


def _norm(text: str) -> str:
    """CRLF -> LF for splitting into lines. A lone CR stays content, as editors and grep count."""
    return text.replace("\r\n", "\n")


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def file_tag(text: str) -> str:
    """4-hex content tag of the whole file, exact bytes (a CRLF<->LF change changes the tag)."""
    return hashlib.blake2b(text.encode("utf-8"), digest_size=2).hexdigest()


def _lines(text: str) -> list[str]:
    text = _norm(text)
    if text == "":
        return []
    parts = text.split("\n")
    if parts[-1] == "":
        parts.pop()
    return parts


def read_view(path: str, text: str, start: int = 1, end: int | None = None) -> str:
    """The model-facing view: `[path#TAG]` then `N:line` rows (optionally a window)."""
    rows = _lines(text)
    end = len(rows) if end is None else min(end, len(rows))
    out = [f"[{path}#{file_tag(text)}]"]
    out += [f"{i}:{rows[i - 1]}" for i in range(max(1, start), end + 1)]
    return "\n".join(out) + "\n"


@dataclass
class Op:
    kind: str            # "replace" | "before" | "after" | "append" | "cut"
    start: int = 0       # first old line (1-based); for before/after the anchor line
    end: int = 0         # last old line (inclusive) for replace/cut
    body: list[str] = field(default_factory=list)
    src: str = ""        # header row as written, for error messages

    def span(self) -> tuple[float, float]:
        """Half-open interval of old-line positions this op claims, for overlap checks.
        Inserts claim a zero-width point between lines."""
        if self.kind in ("replace", "cut"):
            return (self.start, self.end + 1)
        if self.kind == "before":
            return (self.start, self.start)
        if self.kind == "after":
            return (self.start + 1, self.start + 1)
        return (float("inf"), float("inf"))


@dataclass
class Section:
    path: str
    tag: str
    ops: list[Op]


_HEADER = re.compile(r"^\[(?P<path>.+)#(?P<tag>[0-9a-fA-F]{4})\]\s*$")
_PUT_RANGE = re.compile(r"^PUT\s+(\d+)\.=(\d+):\s*$")
_PUT_ONE = re.compile(r"^PUT\s+(\d+):\s*$")           # shorthand: replace one line
_PUT_BEFORE = re.compile(r"^PUT\s+<(\d+):\s*$")
_PUT_AFTER = re.compile(r"^PUT\s+>(\d+):\s*$")
_PUT_APPEND = re.compile(r"^PUT\s+>\$:\s*$")
_CUT_RANGE = re.compile(r"^CUT\s+(\d+)\.=(\d+)\s*$")
_CUT_ONE = re.compile(r"^CUT\s+(\d+)\s*$")


def parse_patch(payload: str) -> list[Section]:
    """Parse one or more `[PATH#TAG]` sections. `*** Begin Patch` / `*** End Patch` and code
    fences around the payload are tolerated."""
    rows = _norm(payload).split("\n")
    sections: list[Section] = []
    cur: Section | None = None
    op: Op | None = None

    def close_op():
        nonlocal op
        if op is not None:
            if op.kind in ("replace", "before", "after", "append") and not op.body:
                raise ParseError(f"`{op.src}` has no `+` body rows (use CUT to delete)")
            cur.ops.append(op)
            op = None

    for n, raw in enumerate(rows, 1):
        row = raw.rstrip("\n")
        stripped = row.strip()
        if stripped in ("*** Begin Patch", "*** End Patch") or stripped.startswith("```"):
            continue
        m = _HEADER.match(stripped)
        if m:
            if cur is not None:
                close_op()
                sections.append(cur)
            cur = Section(m["path"], m["tag"].lower(), [])
            continue
        if op is not None and row.startswith("+"):
            op.body.append(row[1:])
            continue
        if stripped == "":
            # rows[n] is the next row (n counts from 1); a `+` row after an empty one means the
            # empty row sat inside a body
            if op is not None and op.body and n < len(rows) and rows[n].startswith("+"):
                raise ParseError(f"row {n}: empty row inside a `+` body; write a lone `+` for a blank line")
            continue
        if cur is None:
            raise ParseError(f"row {n}: expected a `[PATH#TAG]` header before `{row[:40]}`")
        new = None
        for rx, kind in ((_PUT_RANGE, "replace"), (_PUT_ONE, "replace1"), (_PUT_BEFORE, "before"),
                         (_PUT_AFTER, "after"), (_PUT_APPEND, "append"), (_CUT_RANGE, "cut"),
                         (_CUT_ONE, "cut1")):
            mm = rx.match(stripped)
            if mm:
                g = [int(x) for x in mm.groups()]
                if kind == "replace":
                    new = Op("replace", g[0], g[1])
                elif kind == "replace1":
                    new = Op("replace", g[0], g[0])
                elif kind == "cut":
                    new = Op("cut", g[0], g[1])
                elif kind == "cut1":
                    new = Op("cut", g[0], g[0])
                elif kind == "append":
                    new = Op("append")
                else:
                    new = Op(kind, g[0], g[0])
                new.src = stripped
                break
        if new is None:
            if row.startswith("-"):
                raise ParseError(f"row {n}: removed `-` lines are not sent; name the range in PUT/CUT")
            raise ParseError(f"row {n}: not an op or `+` body row: `{row[:60]}`")
        close_op()
        op = new
    if cur is None:
        raise ParseError("no `[PATH#TAG]` header found")
    close_op()
    sections.append(cur)
    for s in sections:
        if not s.ops:
            raise ParseError(f"section [{s.path}#{s.tag}] has no ops")
    return sections


def _check_ops(ops: list[Op], nlines: int) -> None:
    for op in ops:
        if op.kind == "append":
            continue
        if op.kind in ("replace", "cut") and op.start > op.end:
            raise RangeError(f"`{op.src}`: start {op.start} is after end {op.end}")
        lo = op.start
        hi = op.end if op.kind in ("replace", "cut") else op.start
        if lo < 1 or hi > nlines:
            raise RangeError(f"`{op.src}`: line {lo if lo < 1 else hi} is outside the file (1-{nlines})")
    items = [(op.span(), op.src) for op in ops if op.kind != "append"]
    for i, (a, sa) in enumerate(items):
        for b, sb in items[i + 1:]:
            pa, pb = a[0] == a[1], b[0] == b[1]
            if pa and pb:
                hit = a[0] == b[0]
            elif pa:
                hit = b[0] < a[0] < b[1]
            elif pb:
                hit = a[0] < b[0] < a[1]
            else:
                hit = a[0] < b[1] and b[0] < a[1]
            if hit:
                raise OverlapError(f"`{sa}` and `{sb}` touch the same lines; merge them into one op")


def _apply_on(lines: list[str], ops: list[Op]) -> list[str]:
    """Apply ops (numbered against `lines`) bottom-up so numbers stay valid."""
    out = list(lines)
    appends = [op for op in ops if op.kind == "append"]

    def key(op: Op):
        # bottom-up; at the same position a range goes before an insert so the insert
        # lands in front of the replaced body
        return (op.span()[0], 1 if op.kind in ("replace", "cut") else 0)

    for op in sorted((o for o in ops if o.kind != "append"), key=key, reverse=True):
        if op.kind == "replace":
            out[op.start - 1:op.end] = op.body
        elif op.kind == "cut":
            del out[op.start - 1:op.end]
        elif op.kind == "before":
            out[op.start - 1:op.start - 1] = op.body
        elif op.kind == "after":
            out[op.start:op.start] = op.body
    for op in appends:
        out.extend(op.body)
    return out


def _mixed(text: str) -> bool:
    crlf = text.count("\r\n")
    return 0 < crlf < text.count("\n")


def _apply_keep_eol(text: str, ops: list["Op"]) -> str:
    """For a file with mixed line endings: every kept line keeps its own ending, new rows get the
    file's main ending (review 8, M6). Same ops logic as _apply_on, run on (line, ending) pairs."""
    raw = text.split("\n")
    pairs = []
    for i, part in enumerate(raw):
        last = i == len(raw) - 1
        if last and part == "":
            break
        if last:
            pairs.append((part, ""))  # no trailing newline
        elif part.endswith("\r"):
            pairs.append((part[:-1], "\r\n"))
        else:
            pairs.append((part, "\n"))
    main = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
    def eol_for(o, i):
        # a replaced line keeps its ending: row i of the body takes old line start+i's ending
        if o.kind == "replace" and o.start + i <= o.end and pairs[o.start + i - 1][1]:
            return pairs[o.start + i - 1][1]
        return main
    conv = [Op(o.kind, o.start, o.end, [(b, eol_for(o, i)) for i, b in enumerate(o.body)], o.src)
            for o in ops]
    out = _apply_on(pairs, conv)
    if out and pairs and pairs[-1][1] == "":
        # keep "no newline at end": the old last line gains one only if it is no longer last
        out = [(l, main if e == "" else e) for l, e in out]
        out[-1] = (out[-1][0], "")
    return "".join(l + e for l, e in out)


def _join(lines: list[str], like: str) -> str:
    if not lines:
        return ""
    eol = _eol(like)
    trailing = like.endswith("\n") or like == ""
    return eol.join(lines) + (eol if trailing else "")


def _line_map(old: list[str], new: list[str]) -> dict[int, int]:
    """old line number -> new line number for lines kept equal.

    Diff-tool style: the common head and tail are matched first; a large changed middle is split
    at lines that occur exactly once on each side (patience-diff anchors, longest increasing run);
    difflib only runs on the small pieces left. difflib on a whole 10k-line file takes about half
    a second (results/speed.json)."""
    m: dict[int, int] = {}
    _map_range(old, new, 0, len(old), 0, len(new), m, 0)
    return m


_DIFFLIB_CELLS = 4_000_000  # above len(a) * len(b) this, split at unique anchors first
_GIVE_UP_CELLS = 100_000_000  # a piece still this big after splitting is left unmapped


def _map_range(old, new, a0, a1, b0, b1, m, depth: int) -> None:
    while a0 < a1 and b0 < b1 and old[a0] == new[b0]:
        m[a0 + 1] = b0 + 1
        a0 += 1
        b0 += 1
    while a0 < a1 and b0 < b1 and old[a1 - 1] == new[b1 - 1]:
        m[a1] = b1
        a1 -= 1
        b1 -= 1
    if a0 >= a1 or b0 >= b1:
        return
    # anchors split at most twice deep: hostile inputs could otherwise recurse once per anchor
    if depth < 2 and (a1 - a0) * (b1 - b0) > _DIFFLIB_CELLS:
        anchors = _unique_anchors(old, new, a0, a1, b0, b1)
        if anchors:
            pa, pb = a0, b0
            for i, j in anchors:
                _map_range(old, new, pa, i, pb, j, m, depth + 1)
                m[i + 1] = j + 1
                pa, pb = i + 1, j + 1
            _map_range(old, new, pa, a1, pb, b1, m, depth + 1)
            return
    if (a1 - a0) * (b1 - b0) > _GIVE_UP_CELLS:
        return  # leave this piece unmapped: an edit aimed into it is refused (re-read), never slow
    sm = difflib.SequenceMatcher(a=old[a0:a1], b=new[b0:b1], autojunk=False)
    for tag, i1, i2, j1, _j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                m[a0 + i1 + k + 1] = b0 + j1 + k + 1


def _unique_anchors(old, new, a0, a1, b0, b1) -> list[tuple[int, int]]:
    """(i, j) pairs of lines that occur once in old[a0:a1] and once in new[b0:b1], kept to the
    longest run increasing on both sides."""
    ca: dict[str, int] = {}
    cb: dict[str, int] = {}
    for i in range(a0, a1):
        ca[old[i]] = -1 if old[i] in ca else i
    for j in range(b0, b1):
        cb[new[j]] = -1 if new[j] in cb else j
    pairs = [(i, cb[x]) for x, i in ca.items() if i >= 0 and cb.get(x, -1) >= 0]
    pairs.sort()
    # longest increasing subsequence on j (patience sorting)
    tails: list[int] = []
    tail_idx: list[int] = []
    prev = [-1] * len(pairs)
    for k, (_i, j) in enumerate(pairs):
        pos = bisect.bisect_left(tails, j)
        if pos == len(tails):
            tails.append(j)
            tail_idx.append(k)
        else:
            tails[pos] = j
            tail_idx[pos] = k
        prev[k] = tail_idx[pos - 1] if pos else -1
    out: list[tuple[int, int]] = []
    k = tail_idx[-1] if tail_idx else -1
    while k >= 0:
        out.append(pairs[k])
        k = prev[k]
    return out[::-1]


def _rebase(ops: list[Op], old: list[str], new: list[str]) -> list[Op]:
    lm = _line_map(old, new)
    moved: list[Op] = []
    for op in ops:
        if op.kind == "append":
            moved.append(op)
            continue
        lo = op.start
        hi = op.end if op.kind in ("replace", "cut") else op.start
        targets = range(lo, hi + 1)
        missing = [t for t in targets if t not in lm]
        if missing:
            t = missing[0]
            raise StaleTarget(
                f"`{op.src}`: old line {t} (`{old[t - 1][:50]}`) changed or was removed since "
                f"the read; re-read the file and edit again")
        mapped = [lm[t] for t in targets]
        if mapped != list(range(mapped[0], mapped[0] + len(mapped))):
            raise StaleTarget(f"`{op.src}`: lines {lo}-{hi} are no longer next to each other; re-read")
        n = Op(op.kind, mapped[0], mapped[-1] if op.kind in ("replace", "cut") else mapped[0],
               list(op.body), op.src)
        moved.append(n)
    return moved


def apply_ops(current: str, section: Section, mode: str = "strict",
              snapshot: str | None = None) -> tuple[str, dict]:
    """Apply one section to `current` text. Returns (new_text, info).

    `snapshot` is the text the tag was minted from (needed for rebase when the file changed)."""
    if mode not in ("strict", "rebase"):
        raise ValueError(mode)
    info = {"rebased": False}
    cur_tag = file_tag(current)
    cur_lines = _lines(current)
    # A 4-hex tag can collide: when the snapshot text is known, the file only counts as
    # unchanged if it is byte-identical to it (review 8, M2).
    if cur_tag == section.tag and (snapshot is None or snapshot == current):
        _check_ops(section.ops, len(cur_lines))
        if _mixed(current):
            return _apply_keep_eol(current, section.ops), info
        return _join(_apply_on(cur_lines, section.ops), current), info
    if mode == "strict":
        now = cur_tag if cur_tag != section.tag else f"{cur_tag} (same tag, different text)"
        raise StaleTag(f"[{section.path}#{section.tag}] is stale: the file is now #{now}; "
                       f"re-read it and edit again")
    if snapshot is None or file_tag(snapshot) != section.tag:
        raise StaleTag(f"[{section.path}#{section.tag}]: no snapshot with that tag; re-read the file")
    old_lines = _lines(snapshot)
    _check_ops(section.ops, len(old_lines))
    moved = _rebase(section.ops, old_lines, cur_lines)
    _check_ops(moved, len(cur_lines))
    info["rebased"] = True
    if _mixed(current):
        return _apply_keep_eol(current, moved), info
    return _join(_apply_on(cur_lines, moved), current), info


class Store:
    """Session store: remembers every snapshot it showed, keyed by (path, tag)."""

    def __init__(self, mode: str = "strict", key=None):
        self.mode = mode
        # key(path) names the file: aliases like "a.txt" and "./a.txt" must share one key,
        # or two sections for one file pass the duplicate check (review 8, H1).
        self.key = key or os.path.normpath
        self.snaps: dict[tuple[str, str], str] = {}

    MAX_SNAPS_PER_FILE = 32  # bounded memory (review 8, L8); older tags just need a re-read

    def _remember(self, k: str, text: str) -> None:
        tag = file_tag(text)
        self.snaps.pop((k, tag), None)  # re-insert = newest
        self.snaps[(k, tag)] = text
        mine = [key for key in self.snaps if key[0] == k]
        for key in mine[:-self.MAX_SNAPS_PER_FILE]:
            del self.snaps[key]

    def read(self, path: str, text: str, start: int = 1, end: int | None = None) -> str:
        self._remember(self.key(path), text)
        return read_view(path, text, start, end)

    def edit(self, payload: str, get_text, put_text) -> list[dict]:
        """Parse and apply a payload. get_text(path)->str, put_text(path, text).
        All sections are checked before any file is written."""
        sections = parse_patch(payload)
        keys = [self.key(s.path) for s in sections]
        dup = sorted({s.path for s, k in zip(sections, keys) if keys.count(k) > 1})
        if dup:
            raise ParseError(f"{dup[0]} has more than one section (maybe under another spelling of "
                             f"the path); put all its ops under one header")
        results = []
        staged: list[tuple[str, str]] = []
        for s in sections:
            cur = get_text(s.path)
            snap = self.snaps.get((self.key(s.path), s.tag))
            new, info = apply_ops(cur, s, self.mode, snap)
            if snap is not None:
                self._remember(self.key(s.path), snap)  # in use: keep it newest, so the cap never drops it
            staged.append((s.path, new))
            results.append({"path": s.path, "tag": file_tag(new), "ops": len(s.ops), **info})
        for path, new in staged:
            put_text(path, new)
            self._remember(self.key(path), new)
        return results
