import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import hashline as hl

SRC = "".join(f"line {i}\n" for i in range(1, 11))  # 10 lines


def sec(body, text=SRC, path="a.py"):
    return hl.parse_patch(f"[{path}#{hl.file_tag(text)}]\n{body}")[0]


def ap(body, text=SRC, **kw):
    return hl.apply_ops(text, sec(body, text), **kw)[0]


def L(t):
    return t.splitlines()


# --- tag and view
def test_tag_is_4_hex():
    t = hl.file_tag(SRC)
    assert len(t) == 4 and int(t, 16) >= 0

def test_tag_sees_crlf_change():
    assert hl.file_tag("a\r\nb\r\n") != hl.file_tag("a\nb\n")

def test_crlf_file_keeps_crlf():
    t = "a\r\nb\r\nc\r\n"
    s = hl.parse_patch(f"[f#{hl.file_tag(t)}]\nPUT 2:\n+B\nPUT >$:\n+d")[0]
    assert hl.apply_ops(t, s)[0] == "a\r\nB\r\nc\r\nd\r\n"

def test_lone_cr_is_content_not_a_line_break():
    t = "a\rb\nc\n"
    assert hl.read_view("f", t).splitlines()[1:] == ["1:a\rb", "2:c"] or "1:a\rb" in hl.read_view("f", t)
    s = hl.parse_patch(f"[f#{hl.file_tag(t)}]\nPUT 2:\n+C")[0]
    assert hl.apply_ops(t, s)[0] == "a\rb\nC\n"

def test_tag_changes_with_content():
    assert hl.file_tag(SRC) != hl.file_tag(SRC.replace("line 5", "line five"))

def test_read_view_rows():
    v = hl.read_view("a.py", SRC).splitlines()
    assert v[0] == f"[a.py#{hl.file_tag(SRC)}]" and v[1] == "1:line 1" and v[-1] == "10:line 10"

def test_read_view_window():
    v = hl.read_view("a.py", SRC, 3, 4).splitlines()
    assert v[1:] == ["3:line 3", "4:line 4"]

def test_read_view_empty_file():
    assert hl.read_view("e", "") == f"[e#{hl.file_tag('')}]\n"


# --- ops
def test_replace_range():
    out = L(ap("PUT 3.=4:\n+X\n+Y\n+Z"))
    assert out[1:6] == ["line 2", "X", "Y", "Z", "line 5"] and len(out) == 11

def test_replace_one_shorthand():
    assert L(ap("PUT 1:\n+first"))[0] == "first"

def test_insert_before():
    assert L(ap("PUT <1:\n+top"))[:2] == ["top", "line 1"]

def test_insert_after():
    assert L(ap("PUT >10:\n+bottom"))[-1] == "bottom"

def test_append():
    assert L(ap("PUT >$:\n+end"))[-1] == "end"

def test_cut_range():
    out = L(ap("CUT 2.=9"))
    assert out == ["line 1", "line 10"]

def test_cut_one():
    assert "line 5" not in L(ap("CUT 5"))

def test_blank_body_row():
    assert L(ap("PUT 2:\n+"))[1] == ""

def test_literal_plus_and_minus():
    assert L(ap("PUT 2:\n++x\n+- y"))[1:3] == ["+x", "- y"]

def test_indent_kept():
    assert L(ap("PUT 2:\n+        deep"))[1] == "        deep"

def test_many_ops_numbered_against_original():
    out = L(ap("PUT 2:\n+two\nCUT 5.=6\nPUT >8:\n+after8\nPUT <1:\n+zero"))
    assert out == ["zero", "line 1", "two", "line 3", "line 4", "line 7", "line 8", "after8",
                   "line 9", "line 10"]

def test_insert_before_range_start_lands_in_front():
    out = L(ap("PUT <3:\n+ins\nPUT 3.=4:\n+R"))
    assert out[1:5] == ["line 2", "ins", "R", "line 5"]

def test_insert_after_range_end_lands_behind():
    out = L(ap("PUT 3.=4:\n+R\nPUT >4:\n+ins"))
    assert out[2:5] == ["R", "ins", "line 5"]

def test_trailing_newline_kept():
    assert ap("PUT 1:\n+x").endswith("\n")
    t = "a\nb"
    assert not ap("PUT 1:\n+x", text=t).endswith("\n")

def test_begin_end_patch_and_fences_tolerated():
    tag = hl.file_tag(SRC)
    s = hl.parse_patch(f"```\n*** Begin Patch\n[a.py#{tag}]\nPUT 1:\n+x\n*** End Patch\n```")
    assert s[0].ops[0].kind == "replace"

def test_two_sections():
    p = f"[a#{hl.file_tag('x\n')}]\nPUT 1:\n+y\n[b#{hl.file_tag('z\n')}]\nCUT 1"
    s = hl.parse_patch(p)
    assert [x.path for x in s] == ["a", "b"]


# --- refusals
def test_parse_no_header():
    with pytest.raises(hl.ParseError):
        hl.parse_patch("PUT 1:\n+x")

def test_parse_minus_rows_refused():
    with pytest.raises(hl.ParseError, match="removed"):
        sec("PUT 1:\n-line 1\n+x")

def test_parse_context_rows_refused():
    with pytest.raises(hl.ParseError):
        sec("PUT 1:\n line 1\n+x")

def test_parse_put_without_body():
    with pytest.raises(hl.ParseError, match="no `\\+` body"):
        sec("PUT 1:\nCUT 3")

def test_range_outside_file():
    with pytest.raises(hl.RangeError):
        ap("PUT 9.=11:\n+x")

def test_range_reversed():
    with pytest.raises(hl.RangeError):
        ap("PUT 5.=3:\n+x")

def test_line_zero():
    with pytest.raises(hl.RangeError):
        ap("CUT 0")

def test_overlap_refused():
    with pytest.raises(hl.OverlapError):
        ap("PUT 2.=4:\n+a\nCUT 4.=5")

def test_insert_inside_range_refused():
    with pytest.raises(hl.OverlapError):
        ap("PUT 2.=4:\n+a\nPUT >2:\n+b")

def test_strict_stale_refused():
    s = sec("PUT 1:\n+x")
    changed = SRC.replace("line 9", "line nine")
    with pytest.raises(hl.StaleTag):
        hl.apply_ops(changed, s, "strict")


# --- rebase: the three stale-change kinds
def test_rebase_far_unrelated_change_applies():
    s = sec("PUT 2:\n+two")
    changed = SRC.replace("line 9", "line nine")
    out, info = hl.apply_ops(changed, s, "rebase", SRC)
    assert info["rebased"] and L(out)[1] == "two" and L(out)[8] == "line nine"

def test_rebase_lines_inserted_above_moves_edit():
    s = sec("PUT 5.=6:\n+FIVE\n+SIX")
    changed = "new a\nnew b\n" + SRC
    out, _ = hl.apply_ops(changed, s, "rebase", SRC)
    o = L(out)
    assert o[6:8] == ["FIVE", "SIX"] and o[5] == "line 4" and o[8] == "line 7"

def test_rebase_overlapping_change_refused():
    s = sec("PUT 5.=6:\n+FIVE\n+SIX")
    changed = SRC.replace("line 6", "line six")
    with pytest.raises(hl.StaleTarget, match="old line 6"):
        hl.apply_ops(changed, s, "rebase", SRC)

def test_rebase_insert_anchor_deleted_refused():
    s = sec("PUT >5:\n+x")
    changed = SRC.replace("line 5\n", "")
    with pytest.raises(hl.StaleTarget):
        hl.apply_ops(changed, s, "rebase", SRC)

def test_rebase_needs_snapshot():
    s = sec("PUT 1:\n+x")
    with pytest.raises(hl.StaleTag):
        hl.apply_ops(SRC + "more\n", s, "rebase", None)

def test_rebase_unchanged_file_is_plain_apply():
    out, info = hl.apply_ops(SRC, sec("PUT 1:\n+x"), "rebase", SRC)
    assert not info["rebased"] and L(out)[0] == "x"

def test_rebase_repeated_lines_map_by_position():
    text = "a\nx\nb\nx\nc\n"
    s = hl.parse_patch(f"[f#{hl.file_tag(text)}]\nPUT 4:\n+Y")[0]
    changed = "top\n" + text
    out, _ = hl.apply_ops(changed, s, "rebase", text)
    assert L(out) == ["top", "a", "x", "b", "Y", "c"]


# --- store
def test_store_round_trip_and_new_tag():
    files = {"a.py": SRC}
    st = hl.Store("strict")
    v = st.read("a.py", files["a.py"])
    tag = v.split("#")[1][:4]
    res = st.edit(f"[a.py#{tag}]\nPUT 1:\n+x", files.get, files.__setitem__)
    assert files["a.py"].startswith("x\n") and res[0]["tag"] == hl.file_tag(files["a.py"])

def test_store_old_tag_refused_after_own_edit_strict():
    files = {"a.py": SRC}
    st = hl.Store("strict")
    tag = st.read("a.py", SRC).split("#")[1][:4]
    st.edit(f"[a.py#{tag}]\nPUT 1:\n+x", files.get, files.__setitem__)
    with pytest.raises(hl.StaleTag):
        st.edit(f"[a.py#{tag}]\nPUT 2:\n+y", files.get, files.__setitem__)

def test_store_all_or_nothing():
    files = {"a": "1\n", "b": "2\n"}
    st = hl.Store()
    ta = st.read("a", files["a"]).split("#")[1][:4]
    p = f"[a#{ta}]\nPUT 1:\n+A\n[b#ffff]\nPUT 1:\n+B"
    with pytest.raises(hl.StaleTag):
        st.edit(p, files.get, files.__setitem__)
    assert files == {"a": "1\n", "b": "2\n"}


def test_two_sections_same_path_refused():
    files = {"f": SRC}
    st = hl.Store()
    tag = st.read("f", SRC).split("#")[1][:4]
    with pytest.raises(hl.ParseError, match="more than one section"):
        st.edit(f"[f#{tag}]\nPUT 1:\n+ONE\n[f#{tag}]\nPUT 4:\n+FOUR", files.get, files.__setitem__)
    assert files["f"] == SRC

def test_empty_row_inside_body_refused():
    with pytest.raises(hl.ParseError, match="lone"):
        sec("PUT 2:\n+x\n\n+z")

def test_trailing_empty_row_after_body_ok():
    assert L(ap("PUT 2:\n+x\n\nCUT 4"))[1] == "x"

def test_rebase_refuses_split_range():
    s = sec("PUT 3.=4:\n+X")
    changed = SRC.replace("line 3\nline 4\n", "line 3\ninserted\nline 4\n")
    with pytest.raises(hl.StaleTarget, match="no longer next to each other"):
        hl.apply_ops(changed, s, "rebase", SRC)

def test_hash_in_path():
    t = "x\n"
    s = hl.parse_patch(f"[conf.yaml##host#{hl.file_tag(t)}]\nPUT 1:\n+y")[0]
    assert s.path == "conf.yaml##host" and s.tag == hl.file_tag(t)


def test_line_map_head_tail_valid_and_matches_difflib_on_local_changes():
    import difflib
    import random
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "suite/files/argparse.py").read_text().splitlines(keepends=True)
    rng = random.Random(5)

    def full(old, new):
        sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
        return {i1 + k + 1: j1 + k + 1 for t, i1, i2, j1, _ in sm.get_opcodes() if t == "equal" for k in range(i2 - i1)}

    for _ in range(40):
        old = src[rng.randrange(0, 2000):][:rng.randrange(50, 400)]
        new = list(old)
        at = rng.randrange(0, len(new))
        kind = rng.choice(["ins", "del", "chg"])
        if kind == "ins":
            new[at:at] = ["# teammate\n"] * rng.randrange(1, 4)
        elif kind == "del":
            del new[at:at + rng.randrange(1, 4)]
        else:
            new[at] = "# changed\n"
        m = hl._line_map(old, new)
        ks = sorted(m)
        assert all(old[k - 1] == new[m[k] - 1] for k in ks)          # only equal lines are mapped
        assert [m[k] for k in ks] == sorted(m[k] for k in ks)        # order kept
        assert m == full(old, new) or len(m) >= len(full(old, new))  # never maps fewer lines


def test_rebase_is_fast_on_a_big_file():
    import time
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "suite/files/argparse.py").read_text() * 4
    lines = text.splitlines()
    tag = hl.file_tag(text)
    sec = hl.parse_patch(f"[f#{tag}]\nPUT 8000:\n+{lines[7999]}  # x\n")[0]
    a = time.perf_counter()
    _, info = hl.apply_ops("# a\n" + text, sec, "rebase", snapshot=text)
    assert info["rebased"] and time.perf_counter() - a < 0.2


def test_line_map_anchor_split_valid(monkeypatch):
    """Force the unique-anchor split on small inputs: every mapped pair must be equal lines,
    in order, and a far-apart double change must still map every untouched line."""
    import random
    from pathlib import Path
    monkeypatch.setattr(hl, "_DIFFLIB_CELLS", 50)
    src = (Path(__file__).resolve().parent.parent / "suite/files/argparse.py").read_text().splitlines(keepends=True)
    rng = random.Random(9)
    for _ in range(60):
        old = src[rng.randrange(0, 2200):][:rng.randrange(40, 300)]
        new = list(old)
        for _k in range(rng.randrange(1, 4)):
            at = rng.randrange(0, len(new))
            op = rng.choice(["ins", "del", "chg"])
            if op == "ins":
                new[at:at] = ["# teammate\n"]
            elif op == "del":
                del new[at]
            else:
                new[at] = "# changed\n"
        m = hl._line_map(old, new)
        ks = sorted(m)
        assert all(old[k - 1] == new[m[k] - 1] for k in ks)
        assert [m[k] for k in ks] == sorted(set(m[k] for k in ks))
    old = src[:400]
    new = old[:10] + ["# a\n"] + old[10:390] + ["# b\n"] + old[390:]
    m = hl._line_map(old, new)
    assert len(m) == 400 and m[200] == 201


def test_rebase_two_far_changes_fast_on_real_file():
    import time
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "suite/files/agent_activity.py").read_text()
    L = text.splitlines(keepends=True)
    tag = hl.file_tag(text)
    sec = hl.parse_patch(f"[f#{tag}]\nPUT 5000:\n+{L[4999].rstrip()}  # e\n")[0]
    shifted = "".join(L[:10] + ["# a\n"] + L[10:-10] + ["# b\n"] + L[-10:])
    a = time.perf_counter()
    out, info = hl.apply_ops(shifted, sec, "rebase", snapshot=text)
    assert info["rebased"] and time.perf_counter() - a < 0.06
    assert out.splitlines()[5000] == L[4999].rstrip() + "  # e"


def test_huge_unsplittable_piece_is_refused_not_slow(monkeypatch):
    monkeypatch.setattr(hl, "_GIVE_UP_CELLS", 1000)
    monkeypatch.setattr(hl, "_DIFFLIB_CELLS", 10)
    old = ["a\n", "b\n"] * 50          # no line is unique, so no anchors
    text = "".join(old)
    new = "# a\n" + "".join(old[1:-1]) + "# b\n"   # first and last line changed: no head, no tail
    sec = hl.parse_patch(f"[f#{hl.file_tag(text)}]\nPUT 60:\n+y = 3\n")[0]
    import pytest
    with pytest.raises(hl.StaleTarget):
        hl.apply_ops(new, sec, "rebase", snapshot=text)
