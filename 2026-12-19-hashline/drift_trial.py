#!/usr/bin/env python3
"""Random-drift trial (3:17 AM run, after Review 8 asked for cases where the arms can differ).

For every task in a suite, a seeded random "teammate" changes the file 1-3 times between the
agent's read and its edit: insert a fresh comment line, delete a line, change a line, or insert a
COPY of an existing nearby line (identical lines are what break text search and content mapping).
Half the drifts land within 6 lines of the task's own edit. The truth is computed from exact
positions (we know where the teammate wrote), not from content:
  - no clash (the teammate touched none of the edit's lines): the right answer is both changes;
  - clash (it changed or deleted a line the edit replaces, or inserted inside it): only a refusal
    is right;
  - both inserted at the same point: either order is right (both lines kept).
Each arm applies the task's reference payload (the one the selftest checks) to the drifted file.
No model is involved. Usage: [HARNESS_SUITE=...] python3 -I drift_trial.py [drifts_per_task] [seed] [--v2]  (seeds 20, 21 on the page;
--v2 adds end-of-file appends and per-hunk insert order)
"""
from __future__ import annotations

import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402

ARMS = ("sr_bare", "sr_stale", "hl_strict", "hl_rebase")


def drift(orig_lines, hunks, rng, v2=False):
    """v2 (4:17 AM run): far drifts may also land at end of file (position n), where only an
    append makes sense; the default keeps seeds 20/21 byte-identical."""
    n = len(orig_lines)
    ins = {}            # position p (0..n) -> lines inserted before orig line p
    dele, mod = set(), {}
    focus = [h[1] for h in hunks] or [0]
    for k in range(rng.randint(1, 3)):
        near = rng.random() < 0.5
        if near:
            c = rng.choice(focus)
            i = min(n - 1, max(0, c + rng.randint(-6, 6)))
        else:
            i = rng.randrange(n + 1 if v2 else n)
        kind = rng.choice(("insert", "delete", "change", "copy"))
        if i == n:                      # v2 only: past the last line, only an append fits
            kind = "insert" if kind in ("delete", "change") else kind
            if kind == "copy":
                ins.setdefault(n, []).append(orig_lines[n - rng.choice((1, 2)) if n > 1 else 0])
                continue
        if kind == "insert":
            ins.setdefault(i, []).append(f"# teammate note {k} {rng.randrange(10**6)}")
        elif kind == "copy":
            src = min(n - 1, max(0, i + rng.choice((-2, -1, 1, 2))))
            ins.setdefault(i, []).append(orig_lines[src])
        # (known quirk, kept so seeds 20/21 stay fixed: a delete on an already changed line falls
        # through to the change branch below and replaces that change.)
        elif kind == "delete" and i not in mod:
            dele.add(i)
        elif i not in dele:
            mod[i] = orig_lines[i] + f"  # teammate {k}"
    return ins, dele, mod


def build(orig_lines, ins, dele, mod, hunks=(), task_first=False):
    """Teammate changes, plus the task's hunks (opcodes over orig) when given. task_first is a
    bool (all same-point inserts) or a set of positions where the task's insert goes first."""
    starts = {h[1]: h for h in hunks}
    out, i, n = [], 0, len(orig_lines)
    while i <= n:
        h = starts.get(i)
        if h and h[1] == h[2]:          # pure insert hunk before orig line i
            tf = (i in task_first) if isinstance(task_first, (set, frozenset)) else task_first
            if tf:                      # same-point inserts have no single right order
                out += h[4] + ins.get(i, [])
            else:
                out += ins.get(i, []) + h[4]
        else:
            out += ins.get(i, [])
            if h:
                out += h[4]
                i = h[2]
                continue
        if i < n and i not in dele:
            out.append(mod.get(i, orig_lines[i]))
        i += 1
    return out


def clash(hunks, ins, dele, mod):
    """'hard' when the teammate touched a line the edit replaces (only a refusal is right),
    'order' when both only inserted at the same point (either order keeps both: right),
    None otherwise."""
    kind = None
    touched = set(dele) | set(mod)
    for _, i1, i2, _, _ in hunks:
        if any(i1 <= i < i2 for i in touched) or any(i1 < p < i2 for p in ins):
            return "hard"
        if i1 == i2 and i1 in ins:
            kind = "order"
    return kind


def _swapped_copy(out: str, truth: str, drifted: str | None = None) -> bool:
    """True when out equals truth except for two adjacent lines in swapped order. In this trial that
    happens when the teammate pasted a copy of the target line beside it and the edit went to the
    copy, or an inserted line went to the other side of such a copy. It does not itself check that
    the lines were identical (the page says so)."""
    a, b = out.split("\n"), truth.split("\n")
    if len(a) != len(b):
        return False
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if not (len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]):
        return False
    if drifted is None:
        return True
    # identity check (4:17 AM run): one of the two lines must occur at least twice near the swap in
    # the file the edit was applied to, i.e. there really were identical lines to confuse.
    # The duplicate must sit within 2 lines of the swap in the drifted file (Review 10).
    seen = drifted.rstrip("\n").split("\n")
    win = seen[max(0, diff[0] - 2):diff[0] + 4]
    return win.count(a[diff[0]]) >= 2 or win.count(a[diff[1]]) >= 2


def _split_truths(orig_lines, ins, dele, mod, hunks, trail):
    """Files where a task's same-point insert sits strictly inside the teammate's block of 2+ lines
    inserted at that point: both changes kept, but the teammate's block is split (4:17 AM run)."""
    out = []
    for h in hunks:
        p = h[1]
        if h[1] != h[2] or len(ins.get(p, [])) < 2:
            continue
        for g in range(1, len(ins[p])):
            ins2 = dict(ins)
            ins2[p] = ins[p][:g] + list(h[4]) + ins[p][g:]
            rest = [x for x in hunks if x is not h]
            for tf in _order_sets(rest, ins2):
                out.append("\n".join(build(orig_lines, ins2, dele, mod, rest, tf)) + trail)
    return out


def _order_sets(hunks, ins):
    """Every per-hunk choice of who goes first at same-point inserts (v2)."""
    pts = sorted(h[1] for h in hunks if h[1] == h[2] and h[1] in ins)
    out = []
    for m in range(1 << len(pts)):
        out.append(frozenset(p for k, p in enumerate(pts) if m >> k & 1))
    return out


def run(per_task: int = 40, seed: int = 20, v2: bool = False) -> dict:
    rng = random.Random(seed)
    rows = []
    for task in H.TASKS:
        orig = task.original()
        a, b, ops = H._hunks(orig, task.expected())
        hunks = [(t, i1, i2, a[i1:i2], b[j1:j2]) for t, i1, i2, j1, j2 in ops]
        refs = {"sr": H.ref_sr(task), "hl": H.ref_hl(task)}
        trail = "\n" if orig.endswith("\n") else ""
        for d in range(per_task):
            ins, dele, mod = drift(a, hunks, rng, v2)
            changed = "\n".join(build(a, ins, dele, mod)) + trail
            if changed == orig:
                continue
            ck = clash(hunks, ins, dele, mod)
            is_clash = ck == "hard"
            orders = (_order_sets(hunks, ins) if v2 else (False, True)) if ck == "order" else (False,)
            truths = [] if is_clash else ["\n".join(build(a, ins, dele, mod, hunks, tf)) + trail
                                          for tf in orders]
            for arm in ARMS:
                try:
                    if arm == "sr_bare":
                        out = H.apply_sr(changed, refs["sr"])
                    elif arm == "sr_stale":
                        raise H.ApplyError("File has been modified since read")
                    elif arm == "hl_strict":
                        out = H.apply_hl(changed, refs["hl"], task.file, "strict", snapshot=orig)
                    else:
                        out = H.apply_hl(changed, refs["hl"], task.file, "rebase", snapshot=orig)
                    if is_clash:
                        res = "clash_written"
                    else:
                        if any(H.same(out, t) for t in truths):
                            res = "correct"
                        elif any(_swapped_copy(out.rstrip("\n"), t.rstrip("\n"), changed) for t in truths):
                            res = "edited_identical_copy"
                        elif ck == "order" and any(H.same(out, t) for t in
                                                   _split_truths(a, ins, dele, mod, hunks, trail)):
                            res = "kept_both_split"
                        else:
                            res = "wrong"
                except H.ApplyError:
                    res = "refused_ok" if is_clash else "refused_needless"
                row = {"task": task.id, "drift": d, "arm": arm, "clash": ck, "outcome": res}
                if v2:
                    row["eof"] = len(a) in ins
                rows.append(row)
    summ = {}
    for r in rows:
        s = summ.setdefault(r["arm"], {})
        s[r["outcome"]] = s.get(r["outcome"], 0) + 1
    cases = len(rows) // len(ARMS)
    clashes = sum(1 for r in rows if r["arm"] == "sr_bare" and r["clash"] == "hard")
    order = sum(1 for r in rows if r["arm"] == "sr_bare" and r["clash"] == "order")
    extra = {}
    if v2:
        extra = {"v2": True, "eof_cases": sum(1 for r in rows if r["arm"] == "sr_bare" and r.get("eof"))}
    return {"per_task": per_task, "seed": seed, **extra, "cases": cases, "clashes": clashes,
            "same_point_inserts": order, "summary": summ,
            "wrong_examples": [r for r in rows if r["outcome"] in ("wrong", "clash_written",
                                                                   "edited_identical_copy")][:40]}


def run_eof() -> dict:
    """Targeted end-of-file check (4:17 AM run): for every task, the teammate only appends at the
    end of the file: (a) a new comment line, (b) a copy of the last line, (c) both. No randomness."""
    rows = []
    for task in H.TASKS:
        orig = task.original()
        a, b, ops = H._hunks(orig, task.expected())
        hunks = [(t, i1, i2, a[i1:i2], b[j1:j2]) for t, i1, i2, j1, j2 in ops]
        refs = {"sr": H.ref_sr(task), "hl": H.ref_hl(task)}
        trail = "\n" if orig.endswith("\n") else ""
        n = len(a)
        for kind, lines in (("note", ["# teammate note eof"]), ("copy_last", [a[-1]]),
                            ("both", ["# teammate note eof", a[-1]])):
            ins = {n: list(lines)}
            changed = "\n".join(build(a, ins, set(), {})) + trail
            ck = clash(hunks, ins, set(), {})
            orders = _order_sets(hunks, ins) if ck == "order" else (False,)
            truths = ["\n".join(build(a, ins, set(), {}, hunks, tf)) + trail for tf in orders]
            for arm in ("sr_bare", "hl_rebase"):
                try:
                    out = (H.apply_sr(changed, refs["sr"]) if arm == "sr_bare" else
                           H.apply_hl(changed, refs["hl"], task.file, "rebase", snapshot=orig))
                    if any(H.same(out, t) for t in truths):
                        res = "correct"
                    elif ck == "order" and any(H.same(out, t) for t in
                                               _split_truths(a, ins, set(), {}, hunks, trail)):
                        res = "kept_both_split"
                    else:
                        res = "wrong"
                except H.ApplyError:
                    res = "refused_needless"
                rows.append({"task": task.id, "kind": kind, "arm": arm, "task_appends_at_eof": ck == "order",
                             "outcome": res})
    summ = {}
    for r in rows:
        s = summ.setdefault(r["arm"], {})
        s[r["outcome"]] = s.get(r["outcome"], 0) + 1
    return {"cases": len(rows) // 2, "task_edits_at_eof": sum(1 for r in rows if r["arm"] == "sr_bare"
                                                                and r["task_appends_at_eof"]),
            "summary": summ, "not_correct": [r for r in rows if r["outcome"] != "correct"]}


if __name__ == "__main__" and "--eof" in sys.argv[1:]:
    res = run_eof()
    out = H.HERE / "results" / H._suite_name("drift_eof")
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1)[:3000], out.name)
    sys.exit(0)

if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if x != "--v2"]
    v2 = "--v2" in sys.argv[1:]
    per = int(args[0]) if len(args) > 0 else 40
    seed = int(args[1]) if len(args) > 1 else 20
    res = run(per, seed, v2)
    base = "drift" if seed == 20 else f"drift_s{seed}"
    name = H._suite_name(base + ("_v2" if v2 else ""))
    out = H.HERE / "results" / name
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("cases", "clashes", "same_point_inserts", "summary")}, indent=1), out.name)
