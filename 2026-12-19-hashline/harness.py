"""Edit bake-off harness: str_replace (Claude Code's Edit) vs hashline, plus a stale-file trial.

Model arms (what an edit agent writes):
  sr  JSON list of {"old_string", "new_string", "replace_all"?}, applied with Claude Code's Edit
      rules: old_string must match exactly once unless replace_all, and differ from new_string.
  hl  a hashline patch (FORMAT.md).

Stale trial arms (deterministic, reference payloads applied to a file that changed after the
read):
  sr_bare     str_replace with no staleness check
  sr_stale    str_replace + Claude Code's "file modified since read" refusal
  hl_notag    hashline line numbers with the tag check switched off (why the tag exists)
  hl_strict   hashline, any tag change refuses
  hl_rebase   hashline, moved onto the new file through the snapshot when targets are intact

Usage:
  python3 harness.py selftest            reference payloads must score 25/25 in both arms
  python3 harness.py stale               stale trial table -> results/stale.json
  python3 harness.py prompts RUN         write one prompt per task x arm under runs/RUN/
  python3 harness.py retry-prompts RUN   one retry prompt per refused payload (prompt + payload + error)
  python3 harness.py score RUN           score payloads in runs/RUN/ -> results/RUN.json
  python3 harness.py chain               chain trial -> results/chain.json
  HARNESS_SUITE=hard ...                 the same on the hard round's suite
  HARNESS_SUITE=amb ...                  the ambiguity round r3 (tasks_amb.py)
  HARNESS_SUITE=lk ...                   the LiveKit round r4 (tasks_lk.py, real livekit/agents file)
  HARNESS_SUITE=lkg ...                  the LiveKit tool-call round r6 (tasks_lkg.py, generation.py)
  HARNESS_SUITE=lkm ...                  the LiveKit multi-site round r5 (tasks_lkm.py, agent_activity.py)
"""
from __future__ import annotations

import difflib
import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "suite"))
import hashline as hl  # noqa: E402
import os  # noqa: E402
if os.environ.get("HARNESS_SUITE") == "hard":
    from tasks_hard import TASKS_HARD as TASKS, BY_ID_HARD as BY_ID  # noqa: E402
elif os.environ.get("HARNESS_SUITE") == "lk":
    from tasks_lk import TASKS_LK as TASKS, BY_ID_LK as BY_ID  # noqa: E402
elif os.environ.get("HARNESS_SUITE") == "lkm":
    from tasks_lkm import TASKS_LKM as TASKS, BY_ID_LKM as BY_ID  # noqa: E402
elif os.environ.get("HARNESS_SUITE") == "lkg":
    from tasks_lkg import TASKS_LKG as TASKS, BY_ID_LKG as BY_ID  # noqa: E402
elif os.environ.get("HARNESS_SUITE") == "amb":
    from tasks_amb import TASKS_AMB as TASKS, BY_ID_AMB as BY_ID  # noqa: E402
else:
    from tasks import TASKS, BY_ID  # noqa: E402

ARMS = ("sr", "hl")
STALE_ARMS = ("sr_bare", "sr_stale", "hl_notag", "hl_strict", "hl_rebase")
KINDS = ("a_far", "b_above", "c_overlap", "d_overlap_end")
MARK = "  # concurrent edit"


class ApplyError(Exception):
    pass


# ---------------------------------------------------------------- appliers
def apply_sr(text: str, payload: str) -> str:
    try:
        edits = json.loads(_strip_fence(payload))
    except json.JSONDecodeError as e:
        raise ApplyError(f"payload is not valid JSON: {e}")
    if isinstance(edits, dict):
        edits = [edits]
    if not isinstance(edits, list) or not edits:
        raise ApplyError("payload must be a JSON list of edits")
    for i, ed in enumerate(edits, 1):
        if not isinstance(ed, dict) or "old_string" not in ed or "new_string" not in ed:
            raise ApplyError(f"edit {i}: needs old_string and new_string")
        old, new = ed["old_string"], ed["new_string"]
        if old == new:
            raise ApplyError(f"edit {i}: No changes to make: old_string and new_string are exactly the same.")
        if old == "":
            raise ApplyError(f"edit {i}: old_string is empty")
        n = text.count(old)
        if n == 0:
            raise ApplyError(f"edit {i}: String to replace not found in file.\nString: {old}")
        if n > 1 and not ed.get("replace_all"):
            raise ApplyError(f"edit {i}: Found {n} matches of the string to replace, but replace_all is false. "
                             f"To replace all occurrences, set replace_all to true. To replace only one "
                             f"occurrence, please provide more context to uniquely identify the instance.")
        text = text.replace(old, new) if ed.get("replace_all") else text.replace(old, new, 1)
    return text


def apply_hl(text: str, payload: str, path: str, mode: str = "strict", snapshot: str | None = None,
             check_tag: bool = True) -> str:
    try:
        secs = hl.parse_patch(payload)
    except hl.HashlineError as e:
        raise ApplyError(f"{e.kind}: {e}")
    if len(secs) != 1 or secs[0].path.strip().removeprefix("./") != path:
        raise ApplyError(f"patch must have exactly one section for {path}")
    s = secs[0]
    if not check_tag:
        s = hl.Section(s.path, hl.file_tag(text), s.ops)
    try:
        return hl.apply_ops(text, s, mode, snapshot)[0]
    except hl.HashlineError as e:
        raise ApplyError(f"{e.kind}: {e}")


def _strip_fence(p: str) -> str:
    p = p.strip()
    if p.startswith("```"):
        p = p.split("\n", 1)[1] if "\n" in p else ""
        if p.rstrip().endswith("```"):
            p = p.rstrip()[:-3]
    return p.strip()


def same(a: str, b: str) -> bool:
    return a.rstrip("\n") == b.rstrip("\n")


# ---------------------------------------------------------------- reference payloads
def _lines(t: str) -> list[str]:
    return t.split("\n")[:-1] if t.endswith("\n") else t.split("\n")


def _hunks(orig: str, exp: str):
    a, b = _lines(orig), _lines(exp)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return a, b, [op for op in sm.get_opcodes() if op[0] != "equal"]


def ref_hl(task) -> str:
    orig, exp = task.original(), task.expected()
    a, b, ops = _hunks(orig, exp)
    rows = [f"[{task.file}#{hl.file_tag(orig)}]"]
    for tag, i1, i2, j1, j2 in ops:
        body = ["+" + x for x in b[j1:j2]]
        if tag == "replace":
            rows.append(f"PUT {i1 + 1}.={i2}:")
            rows += body
        elif tag == "delete":
            rows.append(f"CUT {i1 + 1}.={i2}")
        else:  # insert
            rows.append("PUT >$:" if i1 == len(a) else f"PUT <{i1 + 1}:")
            rows += body
    return "\n".join(rows) + "\n"


def ref_sr(task) -> str:
    """Smallest unique old_string per hunk; if that cannot be made to work, one edit spanning
    every hunk (grown until unique)."""
    p = _ref_sr_hunks(task)
    try:
        if same(apply_sr(task.original(), p), task.expected()):
            return p
    except ApplyError:
        pass
    orig, exp = task.original(), task.expected()
    a, b, ops = _hunks(orig, exp)
    lo, hi = ops[0][1], ops[-1][2]
    blo, bhi = ops[0][3], ops[-1][4]
    while True:
        old = "".join(x + "\n" for x in a[lo:hi])
        if hi > lo and orig.count(old) == 1:
            break
        if lo > 0:
            lo -= 1; blo -= 1
        else:
            hi += 1; bhi += 1
    return json.dumps([{"old_string": old, "new_string": "".join(x + "\n" for x in b[blo:bhi])}], indent=1)


def _ref_sr_hunks(task) -> str:
    """Smallest unique old_string per hunk (grow context line by line), applied bottom-up."""
    orig, exp = task.original(), task.expected()
    a, b, ops = _hunks(orig, exp)
    edits = []
    text = orig
    for tag, i1, i2, j1, j2 in reversed(ops):
        lo, hi, blo, bhi = i1, i2, j1, j2
        while True:
            old = "".join(x + "\n" for x in a[lo:hi])
            new = "".join(x + "\n" for x in b[blo:bhi])
            if hi > lo and old and text.count(old) == 1 and old != new:
                break
            # grow upward first: hunks run bottom-up, so lines above are still original
            if lo > 0:
                lo -= 1; blo -= 1
            elif hi < len(a):
                hi += 1; bhi += 1
            else:
                break
        edits.append({"old_string": old, "new_string": new})
        text = text.replace(old, new, 1)
    return json.dumps(edits, indent=1)


# ---------------------------------------------------------------- stale trial
def _changed_line_idx(task) -> int:
    """0-based index in the original of the first line the edit touches (or its anchor)."""
    a, _b, ops = _hunks(task.original(), task.expected())
    tag, i1, i2, _j1, _j2 = ops[0]
    if tag == "insert":
        return max(0, i1 - 1) if i1 > 0 else 0
    return i1


def concurrent(task, kind: str) -> tuple[str, str | None]:
    """(changed file, merged expected or None when the right outcome is a refusal)."""
    orig, exp = task.original(), task.expected()
    a = _lines(orig)
    if kind == "b_above":
        pre = "# concurrent 1\n# concurrent 2\n# concurrent 3\n"
        return pre + orig, pre + exp
    if kind == "d_overlap_end":
        # the last line the edit touches, or for an insert the line right after the insertion
        # point (the anchor of `PUT <N:`), so rebase's anchor check is exercised
        _a, _b, ops = _hunks(orig, exp)
        tg, i1, i2, *_ = ops[-1]
        k = min(i1, len(a) - 1) if tg == "insert" else i2 - 1
        a2 = list(a)
        a2[k] = a2[k] + MARK
        return "\n".join(a2) + ("\n" if orig.endswith("\n") else ""), None
    if kind == "c_overlap":
        k = _changed_line_idx(task)
        a2 = list(a)
        a2[k] = a2[k] + MARK
        return "\n".join(a2) + ("\n" if orig.endswith("\n") else ""), None
    # a_far: the non-blank line farthest from every touched line, unique in orig and exp
    _a, _b, ops = _hunks(orig, exp)
    touched = set()
    for _t, i1, i2, *_ in ops:
        touched.update(range(max(0, i1 - 2), min(len(a), max(i2, i1 + 1) + 2)))
    best, bestd = None, -1
    for i, line in enumerate(a):
        if not line.strip() or i in touched:
            continue
        if orig.count(line + "\n") != 1 or exp.count(line + "\n") != 1:
            continue
        d = min(abs(i - t) for t in touched) if touched else i
        if d > bestd:
            best, bestd = i, d
    if best is None:
        return orig, exp  # tiny file: nothing far away; trial row is skipped
    line = a[best]
    return (orig.replace(line + "\n", line + MARK + "\n", 1),
            exp.replace(line + "\n", line + MARK + "\n", 1))


def _overlap_merged(task) -> str | None:
    """Expected file if the overlap mark were kept next to the edit (only for pure inserts)."""
    a, b, ops = _hunks(task.original(), task.expected())
    if any(op[0] != "insert" for op in ops):
        return None
    k = _changed_line_idx(task)
    line = a[k]
    exp = task.expected()
    if exp.count(line + "\n") != 1:
        return None
    return exp.replace(line + "\n", line + MARK + "\n", 1)


def stale_trial() -> dict:
    rows = []
    for task in TASKS:
        refs = {"sr": ref_sr(task), "hl": ref_hl(task)}
        orig = task.original()
        for kind in KINDS:
            changed, merged = concurrent(task, kind)
            if changed == orig:
                continue
            for arm in STALE_ARMS:
                try:
                    if arm == "sr_bare":
                        out = apply_sr(changed, refs["sr"])
                    elif arm == "sr_stale":
                        # Claude Code's Edit refuses when the file changed since its last read
                        if changed != orig:
                            raise ApplyError("File has been modified since read")
                        out = apply_sr(changed, refs["sr"])
                    elif arm == "hl_notag":
                        out = apply_hl(changed, refs["hl"], task.file, check_tag=False)
                    elif arm == "hl_strict":
                        out = apply_hl(changed, refs["hl"], task.file, "strict")
                    else:
                        out = apply_hl(changed, refs["hl"], task.file, "rebase", snapshot=orig)
                    if merged is None:
                        # an insert can keep the changed neighbour line intact: count that apart
                        # the concurrent line survived and the edit is otherwise exact: the
                        # edit landed next to the change, not on it (only possible for inserts)
                        if MARK in out and same(out.replace(MARK, ""), task.expected()):
                            outcome = "applied_beside_change"
                        elif MARK not in out:
                            outcome = "overwrote_change"
                        else:
                            outcome = "kept_change_wrong_lines"
                    elif same(out, merged):
                        outcome = "correct"
                    elif MARK.strip() not in out and "# concurrent 1" not in out:
                        outcome = "lost_change"
                    else:
                        outcome = "wrong_lines"
                except ApplyError as e:
                    outcome = "refused_ok" if merged is None else "refused_needless"
                rows.append({"task": task.id, "group": task.group, "kind": kind, "arm": arm,
                             "outcome": outcome})
    summary = {}
    for r in rows:
        summary.setdefault(r["arm"], {}).setdefault(r["kind"], {}).setdefault(r["outcome"], 0)
        summary[r["arm"]][r["kind"]][r["outcome"]] += 1
    return {"rows": rows, "summary": summary}


# ---------------------------------------------------------------- prompts for edit agents
FORMAT_SR = """Write your edit as a JSON list. Each item is {"old_string": ..., "new_string": ...}
and may add "replace_all": true. Rules (these are Claude Code's Edit tool rules):
- old_string must match the file text exactly, including indentation, and must occur exactly once
  in the file unless replace_all is true. Add surrounding lines to make it unique.
- Do not include the `N:` line-number prefixes from the view in old_string or new_string.
- Edits apply in order, each to the result of the one before.
- Use \\n for newlines and \\t for tabs inside JSON strings."""

FORMAT_HL = (HERE / "FORMAT.md").read_text().replace("Read the file with hl_read first; ", "")


def view(task, arm: str) -> str:
    text = task.original()
    if arm == "hl":
        return hl.read_view(task.file, text)
    rows = _lines(text)
    return f"[{task.file}]\n" + "\n".join(f"{i}:{r}" for i, r in enumerate(rows, 1)) + "\n"


def prompt(task, arm: str) -> str:
    fmt = FORMAT_SR if arm == "sr" else FORMAT_HL
    kind = "a JSON list of edits" if arm == "sr" else "a hashline patch"
    return (f"You are an editing tool user. Make exactly the change asked for in the file below and\n"
            f"nothing else. Answer with {kind} only, no commentary.\n\n"
            f"## Edit format\n{fmt}\n\n## Change to make\n{task.instruction}\n\n"
            f"## File (each row is `N:` + the line; tabs are real tabs)\n{view(task, arm)}")


def write_prompts(run: str, seed: int = 7) -> list[str]:
    d = HERE / "runs" / run
    d.mkdir(parents=True, exist_ok=True)
    jobs = [(t.id, arm) for t in TASKS for arm in ARMS]
    random.Random(seed).shuffle(jobs)
    for tid, arm in jobs:
        (d / f"{tid}.{arm}.prompt.md").write_text(prompt(BY_ID[tid], arm))
    (d / "order.json").write_text(json.dumps(jobs))
    return [f"{a}.{b}" for a, b in jobs]


def score_one(task, arm: str, payload: str) -> tuple[bool, str]:
    text = task.original()
    try:
        out = apply_sr(text, payload) if arm == "sr" else apply_hl(text, payload, task.file)
    except ApplyError as e:
        return False, str(e)
    return (True, "") if same(out, task.expected()) else (False, "applied but result differs from expected")


def payload_sizes(arm: str, payload: str) -> dict:
    """Characters a payload costs: raw text the model writes, and the JSON tool-call arguments
    Claude Code would carry. sr's payload is JSON already; hl's is wrapped as {"patch": ...}.
    `words` is a rough token proxy (runs of letters/digits plus each other non-space character)."""
    import re as _re
    if arm == "sr":
        try:
            eds = json.loads(_strip_fence(payload))
            eds = eds if isinstance(eds, list) else [eds]
            raw = "".join(e.get("old_string", "") + e.get("new_string", "") for e in eds if isinstance(e, dict))
            js = json.dumps(eds)
        except (json.JSONDecodeError, AttributeError):
            raw, js = payload, payload
    else:
        raw, js = payload, json.dumps({"patch": payload})
    return {"raw": len(raw), "json": len(js), "words": len(_re.findall(r"\w+|[^\w\s]", js))}


def retry_prompt(task, arm: str, payload: str, error: str) -> str:
    return (prompt(task, arm) + "\n## Your previous answer\n" + payload.rstrip() +
            "\n\n## The tool refused it with this error\n" + error.strip() +
            "\n\nWrite a corrected answer in the same format, answer only.\n")


def write_retry_prompts(run: str) -> list[str]:
    """Only a tool refusal gets a retry, as in Claude Code: an edit that applied but is wrong
    comes back as success, so the model never learns of it."""
    d = HERE / "runs" / run
    made = []
    for t in TASKS:
        for arm in ARMS:
            p1 = d / f"{t.id}.{arm}.payload.txt"
            if not p1.exists():
                continue
            ok, err = score_one(t, arm, p1.read_text())
            if ok or err.startswith("applied but"):
                continue
            (d / f"{t.id}.{arm}.retry.prompt.md").write_text(retry_prompt(t, arm, p1.read_text(), err))
            made.append(f"{t.id}.{arm}")
    return made


def score_run(run: str) -> dict:
    d = HERE / "runs" / run
    rows = []
    for t in TASKS:
        for arm in ARMS:
            p1 = d / f"{t.id}.{arm}.payload.txt"
            if not p1.exists():
                continue
            pay1 = p1.read_text()
            ok1, err1 = score_one(t, arm, pay1)
            p2 = d / f"{t.id}.{arm}.retry.payload.txt"
            ok2, pay2 = ok1, ""
            if not ok1 and p2.exists():
                pay2 = p2.read_text()
                ok2, _ = score_one(t, arm, pay2)
            rows.append({"task": t.id, "group": t.group, "arm": arm, "first": ok1, "after_retry": ok2,
                         "error": err1, "silent_wrong": (not ok1) and err1.startswith("applied but"),
                         "chars_in": len(view(t, arm)), "chars_out": len(pay1) + len(pay2),
                         "retried": bool(pay2), "size": payload_sizes(arm, pay1)})
    return {"run": run, "rows": rows}


def suite_hash() -> str:
    h = hashlib.sha256()
    for t in TASKS:
        h.update(t.id.encode()); h.update(t.instruction.encode())
        h.update(t.original().encode()); h.update(t.expected().encode())
    return h.hexdigest()[:16]


def selftest() -> dict:
    res = {"sr": 0, "hl": 0, "fail": []}
    for t in TASKS:
        for arm, ref in (("sr", ref_sr(t)), ("hl", ref_hl(t))):
            ok, err = score_one(t, arm, ref)
            res[arm] += ok
            if not ok:
                res["fail"].append((t.id, arm, err[:120]))
    return res


# ---------------------------------------------------------------- chain trial
def chain_trial() -> dict:
    """An agent makes its edits one call at a time, all written against its one read (no re-read
    between calls). Tasks with 2+ hunks only. sr: one edit per hunk, top to bottom (each old_string
    grown until unique in the current file). hl: one patch per hunk, line numbers from the read."""
    rows = []
    for task in TASKS:
        orig, exp = task.original(), task.expected()
        a, b, ops = _hunks(orig, exp)
        if len(ops) < 2:
            continue
        tag0 = hl.file_tag(orig)
        # hashline: one section per hunk, numbered against the read
        hl_steps = []
        for tg, i1, i2, j1, j2 in ops:
            body = "\n".join("+" + x for x in b[j1:j2])
            if tg == "replace":
                hdr = f"PUT {i1 + 1}.={i2}:\n{body}"
            elif tg == "delete":
                hdr = f"CUT {i1 + 1}.={i2}"
            else:
                hdr = ("PUT >$:" if i1 == len(a) else f"PUT <{i1 + 1}:") + "\n" + body
            hl_steps.append(f"[{task.file}#{tag0}]\n{hdr}\n")
        for arm in ("sr", "hl_strict", "hl_strict_newtag", "hl_strict_reread", "hl_rebase"):
            text, outcome, done = orig, None, 0
            reread_chars = [0]
            for k, (tg, i1, i2, j1, j2) in enumerate(ops):
                try:
                    if arm == "sr":
                        lo, hi = i1, i2
                        while True:
                            old = "".join(x + "\n" for x in a[lo:hi])
                            if hi > lo and text.count(old) == 1:
                                break
                            # edits run top to bottom: grow downward, into lines not yet edited
                            if hi < len(a):
                                hi += 1
                            elif lo > 0:
                                lo -= 1
                            else:
                                raise ApplyError("could not make old_string unique")
                        new = ("".join(x + "\n" for x in a[lo:i1]) + "".join(x + "\n" for x in b[j1:j2])
                               + "".join(x + "\n" for x in a[i2:hi]))
                        text = apply_sr(text, json.dumps([{"old_string": old, "new_string": new}]))
                    elif arm == "hl_strict_newtag":
                        # takes the fresh tag the tool returned but keeps the old line numbers
                        step = hl_steps[k].replace(f"#{tag0}]", f"#{hl.file_tag(text)}]", 1)
                        text = apply_hl(text, step, task.file, "strict")
                    elif arm == "hl_strict_reread":
                        # re-reads before each step: renumber this hunk against the current file
                        shift = sum((o[4] - o[3]) - (o[2] - o[1]) for o in ops[:k])
                        tg2, i1_, i2_, j1_, j2_ = ops[k]
                        body = "\n".join("+" + x for x in b[j1_:j2_])
                        n1, n2 = i1_ + shift, i2_ + shift
                        if tg2 == "replace":
                            hdr = f"PUT {n1 + 1}.={n2}:\n{body}"
                        elif tg2 == "delete":
                            hdr = f"CUT {n1 + 1}.={n2}"
                        else:
                            hdr = ("PUT >$:" if i1_ == len(a) else f"PUT <{n1 + 1}:") + "\n" + body
                        text = apply_hl(text, f"[{task.file}#{hl.file_tag(text)}]\n{hdr}\n", task.file, "strict")
                        if k > 0:
                            reread_chars[0] += len(hl.read_view(task.file, text))
                    else:
                        mode = "strict" if arm == "hl_strict" else "rebase"
                        text = apply_hl(text, hl_steps[k], task.file, mode, snapshot=orig)
                    done += 1
                except ApplyError as e:
                    outcome = f"refused at step {k + 1}"
                    break
            if outcome is None:
                outcome = "correct" if same(text, exp) else "wrong"
            rows.append({"task": task.id, "steps": len(ops), "arm": arm, "outcome": outcome,
                         "steps_done": done, "extra_read_chars": reread_chars[0],
                         "moves_lines": any((o[4] - o[3]) != (o[2] - o[1]) for o in ops)})
    summary = {}
    for r in rows:
        key = "correct" if r["outcome"] == "correct" else ("refused" if r["outcome"].startswith("refused") else "wrong")
        summary.setdefault(r["arm"], {}).setdefault(key, 0)
        summary[r["arm"]][key] += 1
    return {"rows": rows, "summary": summary}


def _suite_name(base: str) -> str:
    """results file for a trial: base.json for the main suite, base_<suite>.json otherwise."""
    suite = os.environ.get("HARNESS_SUITE")
    return f"{base}_{suite}.json" if suite else f"{base}.json"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    if cmd == "selftest":
        r = selftest()
        print(json.dumps(r, indent=1), "suite", suite_hash())
    elif cmd == "stale":
        r = stale_trial()
        (out / _suite_name("stale")).write_text(json.dumps(r, indent=1))
        print(json.dumps(r["summary"], indent=1))
    elif cmd == "prompts":
        print("\n".join(write_prompts(sys.argv[2])))
    elif cmd == "score":
        r = score_run(sys.argv[2])
        (out / f"{sys.argv[2]}.json").write_text(json.dumps(r, indent=1))
        print(len(r["rows"]), "rows")
    elif cmd == "retry-prompts":
        print("\n".join(write_retry_prompts(sys.argv[2])) or "no refusals: nothing to retry")
    elif cmd == "chain":
        r = chain_trial()
        (out / _suite_name("chain")).write_text(json.dumps(r, indent=1))
        print(json.dumps(r["summary"]))
