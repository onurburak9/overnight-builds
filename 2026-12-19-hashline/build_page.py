"""Build the results page (index.html) from results/*.json and the r2 amb1 payloads.
Run from the project folder: python3 -I build_page.py"""
import html
import json
from pathlib import Path

R = Path(__file__).resolve().parent
E = html.escape


def load(name):
    return json.loads((R / "results" / name).read_text())


rows = load("r1.json")["rows"] + load("r2.json")["rows"]
arms = {a: [r for r in rows if r["arm"] == a] for a in ("sr", "hl")}
ok = {a: sum(r["first"] for r in v) for a, v in arms.items()}
n = {a: len(v) for a, v in arms.items()}
size = {a: {k: sum(r["size"][k] for r in v) for k in ("raw", "json", "words")} for a, v in arms.items()}
ratio = {k: size["hl"][k] / size["sr"][k] for k in ("raw", "json", "words")}

GROUPS = [("rep", "Repeated snippets"), ("multi", "Several edit sites"), ("ws", "Whitespace and tabs"),
          ("long", "Long files"), ("edge", "First, last and block ends"), ("amb", "Near-identical blocks"),
          ("trap", "replace_all and substring traps"), ("big", "Rewrites and re-indents"),
          ("far", "End of a 2,690-line file")]
by_group = {}
for r in rows:
    by_group.setdefault(r["group"], {"sr": 0, "hl": 0, "n": 0})
    by_group[r["group"]][r["arm"]] += r["size"]["json"]
    if r["arm"] == "sr":
        by_group[r["group"]]["n"] += 1
gmax = max(max(v["sr"], v["hl"]) for v in by_group.values())
def bar(cls, v):
    w = 100 * v / gmax
    short = " short" if w < 30 else ""  # on phones, short bars keep their value outside
    return f'<div class="b {cls}{short}" style="width:{w:.1f}%"><i>{v:,}</i></div>'


bars = "".join(
    f'<div class="g"><div class="gl">{E(label)} <span>{by_group[g]["n"]} task{"s" if by_group[g]["n"] != 1 else ""}</span></div>'
    + bar("sr", by_group[g]["sr"]) + bar("hl", by_group[g]["hl"]) + "</div>"
    for g, label in GROUPS if g in by_group)

# stale trial, both suites combined
stale = {}
for name in ("stale.json", "stale_hard.json"):
    for arm, kinds in load(name)["summary"].items():
        for kind, outs in kinds.items():
            for o, c in outs.items():
                stale.setdefault(arm, {}).setdefault(kind, {}).setdefault(o, 0)
                stale[arm][kind][o] += c
ARM_NAMES = {"sr_bare": "str_replace, no staleness check", "sr_stale": "str_replace + Claude Code's check",
             "hl_notag": "Line numbers, no tag", "hl_strict": "Hashline, strict", "hl_rebase": "Hashline, rebase"}
KIND_NAMES = {"a_far": "Change far away", "b_above": "Lines added above",
              "c_overlap": "Edited line changed", "d_overlap_end": "Last line or anchor changed"}
GOOD = {"correct", "refused_ok", "applied_beside_change"}
BAD = {"wrong_lines", "overwrote_change", "kept_change_wrong_lines", "lost_change"}


def cell(outs, kind):
    total = sum(outs.values())
    wrong = outs.get("wrong_lines", 0) + outs.get("kept_change_wrong_lines", 0) + outs.get("lost_change", 0)
    over = outs.get("overwrote_change", 0)
    beside = outs.get("applied_beside_change", 0)
    needless = outs.get("refused_needless", 0)
    applied = outs.get("correct", 0)
    refused = outs.get("refused_ok", 0)
    parts = []
    if wrong:
        parts.append(f"{wrong} edited wrong lines")
    if over:
        parts.append(f"{over} overwrote the change")
    if needless:
        parts.append(f"{needless} refused with no need")
    if refused:
        parts.append(f"{refused} refused, as they should")
    if beside:
        parts.append(f"{beside} landed beside the change")
    if applied:
        parts.append(f"{applied} applied correctly")
    cls = "bad" if (wrong or over) else ("warn" if (needless or beside) else "good")
    txt = parts[0] if len(parts) == 1 else "; ".join(x.replace(", as they should", "") for x in parts)
    if len(parts) == 1:
        txt = txt.replace(f"{parts[0].split()[0]} ", f"{parts[0].split()[0]}/{total} ", 1)
    return f'<td class="{cls}">{E(txt)}</td>'


stale_rows = "".join(
    f"<tr><td>{E(ARM_NAMES[a])}</td>" + "".join(cell(stale[a][k], k) for k in KIND_NAMES) + "</tr>"
    for a in ARM_NAMES)

chain = {}
extra = {}
for name in ("chain.json", "chain_hard.json"):
    d = load(name)
    for arm, outs in d["summary"].items():
        for o, c in outs.items():
            chain.setdefault(arm, {}).setdefault(o, 0)
            chain[arm][o] += c
    for r in d["rows"]:
        extra[r["arm"]] = max(extra.get(r["arm"], 0), r["extra_read_chars"])
CHAIN_NAMES = [("sr", "str_replace"), ("hl_strict", "Hashline strict, old tag"),
               ("hl_strict_newtag", "Hashline strict, new tag + old numbers"),
               ("hl_strict_reread", "Hashline strict, re-read every step"), ("hl_rebase", "Hashline rebase")]
chain_rows = ""
for a, label in CHAIN_NAMES:
    c = chain[a]
    tot = sum(c.values())
    txt = (f"{c.get('correct', 0)}/{tot} right" if c.get("correct", 0) == tot else
           f"{c.get('refused', 0)}/{tot} refused at step 2" if c.get("refused") else
           f"{c.get('wrong', 0)}/{tot} silently wrong")
    cls = "good" if c.get("correct", 0) == tot else ("bad" if c.get("wrong") else "warn")
    ex = f"up to {extra[a]:,} chars re-read" if extra.get(a) else "none"
    chain_rows += f'<tr><td>{E(label)}</td><td class="{cls}">{E(txt)}</td><td>{E(ex)}</td></tr>'

_r2b = load("r2b.json")["rows"]
r2b_ratio = sum(r["size"]["json"] for r in _r2b if r["arm"] == "hl") / sum(r["size"]["json"] for r in _r2b if r["arm"] == "sr")
_r3 = load("r3.json")["rows"]
r3_ok = {a: sum(r["first"] for r in _r3 if r["arm"] == a) for a in ("sr", "hl")}
r3_ratio = sum(r["size"]["json"] for r in _r3 if r["arm"] == "hl") / sum(r["size"]["json"] for r in _r3 if r["arm"] == "sr")
_r4 = load("r4.json")["rows"] + load("r4b.json")["rows"]
r4_ok = {a: sum(r["first"] for r in _r4 if r["arm"] == a) for a in ("sr", "hl")}
r4_n = {a: sum(1 for r in _r4 if r["arm"] == a) for a in ("sr", "hl")}
r4_ratio = sum(r["size"]["json"] for r in _r4 if r["arm"] == "hl") / sum(r["size"]["json"] for r in _r4 if r["arm"] == "sr")
_lt = load("loop_lk_teammate.json")["runs"]
lt_ok = sum(v["exact_match"] for v in _lt.values())
_r5 = load("r5.json")["rows"]; _r5b = load("r5b.json")["rows"]
r5_first = {a: sum(r["first"] for r in _r5 if r["arm"] == a) for a in ("sr", "hl")}
r5b_first = {a: sum(r["first"] for r in _r5b if r["arm"] == a) for a in ("sr", "hl")}
_ck = load("chain_lkm.json")["summary"]
_r6 = load("r6.json")["rows"] + load("r6b.json")["rows"]
r6_n = {a: sum(1 for r in _r6 if r["arm"] == a) for a in ("sr", "hl")}
r6_ok = {a: sum(r["first"] for r in _r6 if r["arm"] == a) for a in ("sr", "hl")}
r6_ratio = sum(r["size"]["json"] for r in _r6 if r["arm"] == "hl") / sum(r["size"]["json"] for r in _r6 if r["arm"] == "sr")
_s6 = load("stale_lkg.json")["summary"]
_lg = load("loop_gen_teammate.json")["runs"]
lg_ok = sum(v["exact_match"] for v in _lg.values())
r5c_first = sum(r["first"] for r in load("r5c.json")["rows"] if r["arm"] == "hl")
_sp = {(r["file"], r["copies"]): r for r in load("speed.json")["rows"]}
_big = _sp[("agent_activity.py", 4)]
_far6 = load("speed.json")["two_far_changes"]["lines_6518_now"][0]
sr_pay = (R / "runs/r2/amb1.sr.payload.txt").read_text().strip()
hl_pay = (R / "runs/r2/amb1.hl.payload.txt").read_text().strip()
_ed = json.loads(sr_pay)[0]
sr_pretty = "old_string:\n" + _ed["old_string"] + "\n\nnew_string:\n" + _ed["new_string"]
mcp = (R / "mcp.json").read_text().strip()
# random-drift trial (drift_trial.py), summed over the five suites
_dr = [load(f"{base}{suf}.json") for base in ("drift", "drift_s21")
       for suf in ("", "_hard", "_lk", "_lkg", "_lkm")]  # two seeds, 20 and 21
dr_cases = sum(d["cases"] for d in _dr)
dr_clash = sum(d["clashes"] for d in _dr)
dr = {}
for _d in _dr:
    for _a, _s in _d["summary"].items():
        for _k, _v in _s.items():
            dr.setdefault(_a, {}).setdefault(_k, 0)
            dr[_a][_k] += _v
for _a in dr:  # a same-point insert placed between two teammate lines still keeps both changes
    dr[_a]["correct"] = dr[_a].get("correct", 0) + dr[_a].pop("kept_both_split", 0)
# v2 pass (fresh seed 22, --v2: end-of-file appends, every per-hunk insert order) and the end-of-file check
_v2 = [load(f"drift_s22_v2{suf}.json") for suf in ("", "_hard", "_lk", "_lkg", "_lkm")]
v2_cases = sum(d["cases"] for d in _v2)
v2_eof = sum(d["eof_cases"] for d in _v2)
v2 = {}
for _d in _v2:
    for _a, _s in _d["summary"].items():
        for _k, _v in _s.items():
            v2.setdefault(_a, {}).setdefault(_k, 0)
            v2[_a][_k] += _v
for _a in v2:
    v2[_a]["correct"] = v2[_a].get("correct", 0) + v2[_a].pop("kept_both_split", 0)
_eof = [load(f"drift_eof{suf}.json") for suf in ("", "_hard", "_lk", "_lkg", "_lkm")]
eof_cases = sum(d["cases"] for d in _eof)
eof_ok = {a: sum(d["summary"][a].get("correct", 0) for d in _eof) for a in ("sr_bare", "hl_rebase")}
eof_ref = sum(d["summary"]["sr_bare"].get("refused_needless", 0) for d in _eof)
DR_NAMES = {"sr_bare": "str_replace, no read check", "sr_stale": "str_replace + Claude Code's read check",
            "hl_strict": "hashline strict", "hl_rebase": "hashline rebase"}
drift_rows = "".join(
    f"<tr><th>{E(DR_NAMES[a])}</th><td data-label='Both changes kept'>{dr[a].get('correct', 0):,}</td>"
    f"<td data-label='Needless refusal'>{dr[a].get('refused_needless', 0):,}</td>"
    f"<td data-label='Clash refused'>{dr[a].get('refused_ok', 0):,}</td>"
    f"<td data-label='Silently wrong'>{dr[a].get('clash_written', 0) + dr[a].get('wrong', 0):,}</td>"
    f"<td data-label='Edited the twin line'>{dr[a].get('edited_identical_copy', 0):,}</td></tr>"
    for a in DR_NAMES)

page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Overnight 2026-12-19: Hashline for Claude Code</title>
<meta name="claude:search" content="Results of an overnight experiment porting line-anchored hashline edits to Claude Code as an MCP tool and comparing them with exact-text str_replace edits. Shows a verdict, the same edit in both formats side by side, bars of payload size by task group, and tables for stale-file and multi-step edit trials. An engineering datasheet in cobalt and white.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600&family=Inter:wght@400;600&display=swap">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0a0d18);--ink:light-dark(#0b0b10,#e8ebf5);--mute:light-dark(#4a5068,#a3aac4);--pale:light-dark(#eef2ff,#141a30);--line:light-dark(#d5dcf5,#27304f);--c:#1240e0;--hl:light-dark(#1240e0,#6d8cff);--sr:light-dark(#9aa3c0,#5a6386);--good:light-dark(#0b7a43,#4cd28b);--bad:light-dark(#b3261e,#ff8a80);--warn:light-dark(#8a5a00,#f2c14e)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}}
h1,h2{{font-family:"Space Grotesk",system-ui,sans-serif;line-height:1.05;margin:0}}
h1{{font-size:clamp(30px,4.6vw,48px);font-weight:600;max-width:26ch}}
h2{{font-size:26px;font-weight:600;margin:0 0 12px}}
header{{background:var(--c);color:#fff;padding:28px 16px 24px}}
header p{{margin:12px 0 0;max-width:68ch;color:#dfe6ff}}
.w{{max-width:1240px;margin:0 auto;padding:0 16px}}
.figs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:0;border-bottom:1px solid var(--line)}}
.fig{{padding:18px 16px;border-right:1px solid var(--line)}}.fig b{{display:block;font:600 34px/1.1 "Space Grotesk",sans-serif;color:var(--hl)}}
.fig span{{color:var(--mute);font-size:14px}}
section{{padding:28px 0;border-bottom:1px solid var(--line)}}
.two{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}}
.pane{{background:var(--pale);padding:14px}}.pane h3{{margin:0 0 6px;font:600 15px Inter,sans-serif}}
.pane .n{{color:var(--mute);font-size:14px;margin:0 0 8px}}
pre{{overflow-x:auto;margin:0;font:13px/1.45 ui-monospace,Menlo,Consolas,monospace;white-space:pre}}
.g{{display:grid;grid-template-columns:minmax(0,15em) minmax(0,1fr);column-gap:12px;row-gap:3px;margin:0 0 10px;padding-right:4em}}
.gl{{grid-row:span 2;font-size:14px}}.gl span{{display:block;color:var(--mute);font-size:13px}}
.b{{height:20px;position:relative;min-width:2px}}.b i{{position:absolute;left:calc(100% + 6px);top:0;font:13px/20px Inter,sans-serif;font-style:normal;white-space:nowrap;color:var(--mute)}}
.b.sr{{background:var(--sr)}}.b.hl{{background:var(--hl)}}
.key{{display:flex;gap:18px;flex-wrap:wrap;font-size:14px;margin:0 0 14px}}.key s{{display:inline-block;width:14px;height:14px;vertical-align:-2px;margin-right:6px;text-decoration:none}}
table{{border-collapse:collapse;width:100%;font-size:15px}}th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-weight:600;font-size:14px;color:var(--mute)}}td.good{{color:var(--good)}}td.bad{{color:var(--bad);font-weight:600}}td.warn{{color:var(--warn)}}
.scroll{{overflow-x:auto}}
ul{{padding-left:20px;margin:8px 0}}li{{margin:4px 0;max-width:75ch}}
.code{{position:relative}}.code button{{position:absolute;top:8px;right:8px;font:600 14px Inter,sans-serif;min-height:44px;padding:0 14px;border:0;background:var(--c);color:#fff;cursor:pointer}}
.code button:focus-visible{{outline:3px solid var(--warn);outline-offset:2px}}
a{{color:var(--hl)}}p{{max-width:75ch}}
footer{{padding:20px 0 40px;color:var(--mute);font-size:14px}}
@media(max-width:600px){{.g{{padding-right:3.5em}}table{{font-size:13px}}.stack thead{{display:none}}.stack tr{{display:grid;padding-block:10px}}.stack td{{display:flow-root;border:0;padding:3px 0;padding-inline-start:9.5em;text-align:start}}.stack td::before{{content:attr(data-l);float:inline-start;width:9em;margin-inline-start:-9.5em;white-space:normal;color:var(--mute)}}.g{{grid-template-columns:minmax(0,1fr)}}.gl{{grid-row:auto}}.stack td::before{{font-weight:400}}}}
</style><script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script></head><body>
<header><div class="w"><h1>Hashline edits were about as accurate as Claude Code's str_replace and wrote about half as much</h1>
<p>oh-my-pi (omp) edits files by line number plus a 4-hex file tag (a hash of the file as the agent read it) instead of retyping old text. I ported that format to Claude Code as an MCP tool and gave {n["sr"]} edit tasks to fresh Claude sub-agents in each format. The tag's mode decides whether it is safe: use <b>rebase</b> (line numbers are mapped through any change made since the read, and an edit is refused only if its own lines changed), not strict (any change since the read refuses). On 19 more tasks in 4 later suites, including real LiveKit Agents code, hashline missed once on the first try: a repeated file header, refused and fixed on retry.</p></div></header>
<div class="w"><div class="figs">
<div class="fig"><b>{ok["hl"]}/{n["hl"]} vs {ok["sr"]}/{n["sr"]}</b><span>tasks right on the first try, hashline vs str_replace</span></div>
<div class="fig"><b>{ratio["json"]:.2f}&times;</b><span>characters written as tool arguments ({ratio["raw"]:.2f}&times; raw text, {ratio["words"]:.2f}&times; by a rough token proxy)</span></div>
<div class="fig"><b>0</b><span>rebase edits that overwrote someone else's change; 8 inserts or appends went through next to one (str_replace: 6)</span></div>
<div class="fig"><b>8/8</b><span>multi-step chains refused at step 2 by strict mode unless the agent re-reads (rebase: 8/8 right); taking the new tag with old numbers went silently wrong in 2</span></div>
</div>

<section><h2>The same edit in both formats</h2>
<p>Task: in argparse.py's <code>print_help</code> only (its twin <code>print_usage</code> has the same three lines), change <code>_sys.stdout</code> to <code>_sys.stderr</code>. These are the sub-agents' real answers.</p>
<div class="two">
<div class="pane"><h3>str_replace (Claude Code's Edit)</h3><p class="n">Retypes enough lines to be unique: {len(_ed["old_string"]) + len(_ed["new_string"])} characters of edit text.</p><pre>{E(sr_pretty)}</pre></div>
<div class="pane"><h3>Hashline</h3><p class="n">Names the line from the read: {len(hl_pay)} characters of edit text.</p><pre>{E(hl_pay)}</pre></div>
</div></section>

<section><h2>Hashline wrote less in every task group of the main rounds</h2>
<div class="key"><span><s style="background:var(--sr)"></s>str_replace</span><span><s style="background:var(--hl)"></s>hashline</span><span>characters written as JSON tool arguments, all tasks in the group</span></div>
{bars}
<p>Both formats got every task right, so the difference is cost, not accuracy. Hashline wrote less in 32 of the 33 tasks (in one, multi5, it wrote 135 characters to str_replace's 122). The biggest savings are where str_replace must retype many lines: renames inside one function, replace_all traps and re-indents.</p></section>

<section><h2>When the file changed after the read, rebase was nearly as safe as plain str_replace</h2>
<p>For all {n["sr"]} tasks, each arm's correct edit was applied to a file that someone else had changed after the read, four ways. No model was involved here.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Arm</th>{"".join(f"<th>{E(v)}</th>" for v in KIND_NAMES.values())}</tr></thead><tbody>{stale_rows}</tbody></table></div>
<p>Strict mode behaves like Claude Code's own "modified since read" check: always safe, but it refuses even when the change was nowhere near the edit. Line numbers without the tag are the real danger, which is why omp has the tag. Rebase maps the edit through the snapshot it kept at read time and refuses only when a line the edit touches changed.</p></section>

<section><h2>With random edits from a teammate, rebase kept both changes most often</h2>
<p>A harder version of the check above, added after a late review asked for cases where the formats could differ. For every task in five of the six suites (all but the 4-task ambiguity round), a seeded random teammate changed the file 1 to 3 times after the read: a new comment line, a deleted line, a changed line, or a copy of a nearby line (identical lines are what trip up both text search and content mapping). Half of the changes landed within 6 lines of the edit. The right answer comes from the exact positions of both changes, not from content: both changes kept when the teammate stayed off the edited lines, a refusal when it changed or deleted one of them or inserted a line inside the block being replaced. {dr_cases:,} cases over two random seeds, {dr_clash} of them real clashes; no model involved (<code>drift_trial.py</code>). "Edited the twin line" means two adjacent lines came out in swapped order against the expected file: mostly the teammate pasted a copy of the target line beside it and the edit went to the copy (no tool can tell the two apart by content), and in 2 of rebase's {dr["hl_rebase"].get("edited_identical_copy", 0)} an inserted line went on the other side of such a pasted copy. The swap only counts when one of the two lines really occurs twice, within two lines of the swap, in the changed file. One case each for str_replace and rebase put the edit's new line between two lines the teammate inserted at the same point; both changes survive, so it counts as kept.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Arm</th><th>Both changes kept</th><th>Needless refusal</th><th>Clash refused</th><th>Silently wrong</th><th>Edited the twin line</th></tr></thead><tbody>{drift_rows}</tbody></table></div>
<p>Rebase kept both changes in {dr["hl_rebase"].get("correct", 0):,} cases against {dr["sr_bare"].get("correct", 0):,} for plain str_replace, which refused needlessly {dr["sr_bare"].get("refused_needless", 0)} times, whenever its old text, context lines included, no longer appeared exactly once. Rebase was silently wrong {dr["hl_rebase"].get("clash_written", 0) + dr["hl_rebase"].get("wrong", 0)} times, str_replace {dr["sr_bare"].get("clash_written", 0) + dr["sr_bare"].get("wrong", 0)}. All of rebase's silent errors wrote through a real clash instead of refusing it, 5 of them a pasted copy inside the replaced block; each of them, and all {dr["hl_rebase"].get("edited_identical_copy", 0)} of its twin-line edits, involved a copied or blank line next to the edit, the known weak spot (one seed alone gave rebase 1 twin-line edit, the other 7, so these counts are small and noisy). Strict mode and Claude Code's own check (simulated here as a refusal on any change) refuse every changed file, so with a busy teammate they mean a re-read for nearly every edit.</p>
<p>Two later checks point the same way. A pass on a third seed ({v2_cases:,} cases) also let the teammate append past the last line ({v2_eof} of the cases did) and accepted every order of same-point inserts edit by edit: rebase kept both changes {v2["hl_rebase"].get("correct", 0):,} times against {v2["sr_bare"].get("correct", 0):,}, refused needlessly {v2["hl_rebase"].get("refused_needless", 0)} times against {v2["sr_bare"].get("refused_needless", 0)}, and was silently wrong {v2["hl_rebase"].get("clash_written", 0) + v2["hl_rebase"].get("wrong", 0)} times against {v2["sr_bare"].get("clash_written", 0) + v2["sr_bare"].get("wrong", 0)}, with {v2["hl_rebase"].get("edited_identical_copy", 0)} twin-line edits against {v2["sr_bare"].get("edited_identical_copy", 0)}. A targeted end-of-file check ({eof_cases} cases: a new line, a copy of the last line, or both, appended after the read) had rebase right {eof_ok["hl_rebase"]} times and str_replace {eof_ok["sr_bare"]}; str_replace's {eof_ref} refusals all came when the pasted copy made the old text appear twice.</p></section>

<section><h2>Editing one step at a time needs rebase</h2>
<p>Agents usually make several edits from one read. Here each edit was its own call, numbered against that read.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Arm</th><th>Result</th><th>Extra reading</th></tr></thead><tbody>{chain_rows}</tbody></table></div>
<p>Taking the new tag the tool returns but keeping old line numbers is silently wrong whenever an earlier step added or removed lines. The MCP server now tells the agent what to do after each edit.</p>
<p>A live check with the real server: two fresh sub-agents made the same 3-step edit through it, one per mode, and both followed the tool's note. Both files came out exactly right. Strict took 6 calls, including 3 whole-file reads; rebase took 4 calls with 1 read.</p>
<p>A second live check on argparse.py (2,690 lines), where the agent can only read windows and may use grep: four fresh sub-agents, two per mode, made 3 edits from the top to the bottom of the file. All four files came out exactly right with no refusals. Both rebase agents re-read a small window before each edit anyway, though the tool said the old numbers still held, so the two modes cost the same: 6 or 7 window reads and 850 to 1,692 characters read in all. The large re-read cost in the table above assumes whole-file reads; with windows, strict is cheap too. Rebase still saves refusals when someone else changes the file.</p>
<p>A third live check added a second writer. Just before the agent's 1st edit call it put 3 lines near the top of the file, and just before the 3rd edit call it added a comment to the very line the agent's last edit targets. Four fresh sub-agents again, two per mode, were told only that someone else may be editing the file. All four files came out exactly right, with the other writer's lines kept and both comments on the shared line. Strict refused 2 edits each, both over changes far from the edit. Rebase refused 1 edit each, the real clash on the shared line, and carried the first edit through the 3 new lines by itself. In those strict runs the 2nd change landed during a retry, so the agents saw it before their last edit and never met the clash. A rerun timed the 2nd change to land after two edits had gone through, so every agent met it (three more fresh sub-agents): again all exact, both strict agents refused once for the far change and once for the clash, and rebase refused only the clash. Both modes keep the other writer's work; rebase spends one refusal fewer per far-away change.</p></section>

<section><h2>Try it in Claude Code</h2>
<p>The server is one Python file with no dependencies (hashline_mcp.py, with hashline.py and FORMAT.md beside it). Add it to a project's <code>.mcp.json</code>, with the absolute path filled in:</p>
<div class="code"><pre class="pane" id="mcp">{E(mcp)}</pre><button id="cp" type="button">Copy</button></div>
<p>It adds <code>hl_read</code> and <code>hl_edit</code> beside the built-in Edit tool and keeps each file's line endings. It could not be tried inside a real Claude Code session tonight.</p>
<p>For a fair first try, make it the only file-edit tool in one test project (Bash can still write files): put <code>{{"permissions": {{"deny": ["Edit", "Write"]}}}}</code> in that project's <code>.claude/settings.local.json</code>, and take it out afterwards. Claude Code asks once before it uses a server from <code>.mcp.json</code>.</p>
<p>Also in the files: stream_rules.py, omp's "stream rules" idea as a Claude Code PreToolUse hook. A rule stays out of the context until a Write, Edit or hl_edit would add text matching its pattern; then the hook blocks that call and hands the rule back to the agent. rules.example.json has three voice agent rules (no print(), no time.sleep() in async code, no keys in files). Tested on recorded hook inputs only.</p>
<p>And advisor_hook.py, omp's "advisor": a second model reads each batch of the agent's tool calls and sends short notes back beside the results; at the end of the turn a blocker stops the agent from finishing once, and a concern is shown to you. In a blind check on 13 recorded turns of voice agent coding work (fresh sub-agents as the advisor, two rounds), all 5 planted mistakes got a blocker: a test edited to pass, "done" with no test run, a rewrite after "nothing else", a test that can't fail, and an edit made to the wrong one of two similar functions. One also caught a real missing import. Of 8 clean turns, 5 ended silently, 2 showed you a concern, and 1 was blocked: the agent had honestly stopped short of an upgrade the user asked it to finish. After round 1 a concern stopped blocking, since a fair-but-minor point there cost an extra turn. The nested model call was not tried in a real Claude Code session.</p></section>

<section><h2>What this does not show</h2><ul>
<li>One sample per task and format in the main rounds: a tie at {ok["sr"]}/{n["sr"]} means both are reliable on these tasks, not that they are equal. A repeat of the 8 hard tasks with 16 new agents gave the same result: 8/8 each, hashline at {r2b_ratio:.2f}&times; as JSON. An extra round of 4 tasks where the target line appears 3 to 5 times word for word in argparse.py, and only the class or branch says which, gave {r3_ok["sr"]}/4 and {r3_ok["hl"]}/4, hashline at {r3_ratio:.2f}&times;. A repeat run (r3b) came back byte-identical to the first, str_replace answers included, so it is not counted as a second sample. In the first run both formats "failed" the same task: the checker had the wrong occurrence, and the agents were right.</li>
<li>On real voice agent code: 6 edits a LiveKit developer would make in LiveKit Agents' <code>voice/audio_recognition.py</code> (2,672 lines; VAD silence margin, a line inside <code>_clear_user_turn</code> that appears 3 times, a log line, a new parameter far down, an error message, a deleted comment), each done twice by fresh agents: str_replace {r4_ok["sr"]}/{r4_n["sr"]}, hashline {r4_ok["hl"]}/{r4_n["hl"]}, hashline at {r4_ratio:.2f}&times; as JSON. The 6 hashline answers came out byte-identical in both runs (there is one natural way to write each); the str_replace answers varied in how much context they quoted. Same picture as the stdlib rounds. The teammate check on the same file, through the real tool (4 fresh agents; another writer adds 3 lines at the top, then comments the line the 3rd edit targets): {lt_ok}/4 files exact with the other writer's lines kept; strict refused 2 edits per agent, rebase 1, the real clash.</li>
<li>Another LiveKit file, its tool-execution code: 6 edits in <code>voice/generation.py</code> (1,615 lines; the unknown-tool log line, whose <code>extra=</code> line appears twice; the <code>tool_choice</code> error, whose two <code>extra</code> keys appear 3 times; a clamp, an output text, a comment, a far-down string), each done twice by fresh agents: str_replace {r6_ok["sr"]}/{r6_n["sr"]}, hashline {r6_ok["hl"]}/{r6_n["hl"]}, hashline at {r6_ratio:.2f}&times; as JSON. Both formats found the right copy of the repeated lines every time, and again the 6 hashline answers came out byte-identical in both runs (5 of the 6 str_replace answers matched too, so the repeat adds little new evidence). The one task where hashline wrote more was the far-down string change (151 vs 110 JSON characters), where the full replacement row is longer than a short quoted fragment. The teammate check through the real tool on this file (4 fresh agents; another writer adds 3 lines at the top, then comments the line the 3rd edit inserts after, the first of 5 identical lines): {lg_ok}/4 files exact with the other writer's lines kept; strict refused 2 edits per agent, rebase 1, the real clash, as on the other LiveKit file. In the stale check on this file, rebase kept all 12 far and above edits right ({_s6["hl_rebase"]["a_far"].get("correct", 0)} + {_s6["hl_rebase"]["b_above"].get("correct", 0)}) while strict refused all 12 needlessly, and an untagged hashline wrote to the wrong lines in {_s6["hl_notag"]["b_above"].get("wrong_lines", 0)} of 6 above cases.</li>
<li>Several edits in one answer, on LiveKit Agents' <code>voice/agent_activity.py</code> (6,518 lines; 3 tasks with 2 or 3 sites each, far apart): first try str_replace {r5_first["sr"]}/3, hashline {r5_first["hl"]}/3. The one miss is the only hashline format error of the night: the agent wrote the file's header twice, once per edit, likely reading the format doc's "Repeat the header for each file" as "for each edit". The tool refused it, nothing was written, and the retry was right. The doc now says "One header per file"; with it, 3 new agents per format went {r5b_first["sr"]}/3 and {r5b_first["hl"]}/3, and 3 more hashline agents {r5c_first}/3. Made one call at a time from one read, the same edits: rebase {_ck["hl_rebase"].get("correct", 0)}/3 right; a strict agent that takes the new tag but keeps its old line numbers got {_ck["hl_strict_newtag"].get("wrong", 0)} of 3 wrong, silently. Through the real tool (2 fresh agents, the 3-site task as 3 calls): both files exact, and both agents read a small window again before each edit, strict as told and rebase by choice, about 1,000 characters of reads each.</li>
<li>Speed: a full read of a {_big["lines"]:,}-line file takes {_big["read_ms"]:.0f} ms and a strict edit {_big["strict_edit_ms"]:.0f} ms. A rebased edit there first took {_big["rebase_edit_ms_before_head_tail_fix"]/1000:.1f} s (difflib over the whole file); matching the unchanged head and tail first brought it to {_big["rebase_edit_ms"]:.0f} ms, with the same results in every trial. With two far-apart changes by a teammate, head and tail no longer help: lines that occur once on each side now split the file first (as patience diff does), so a rebased edit on the 6,518-line LiveKit file takes {_far6:.0f} ms instead of 101 ms. When a piece is still huge (in the test, a file repeated 4 times, so no line is unique), the edit is refused with a re-read message rather than spending seconds.</li>
<li>52 tasks in six suites (main 25, hard 8, ambiguity 4, LiveKit 6, LiveKit tool execution 6, LiveKit multi-site 3); the hard round reuses the names multi1 and ws1 for different tasks.</li>
<li>Most tasks were easy for this model. Only 2 of the 5 "repeated snippet" tasks really repeat their target; the hard round's 8 tasks are the stronger test.</li>
<li>The bake-off agents wrote each format as text from a prompt; the live checks (23 agents in all) used the real tool in a loop. The retry step ran once, in the LiveKit multi-site round.</li>
<li>Sizes are characters and a rough token proxy, not billed tokens.</li>
<li>Rebase finds lines by content. If a teammate deletes or changes one of several identical lines (a blank line, a lone <code>)</code>), an edit aimed at the gone line can land on a surviving identical one instead of being refused. A fuzz test of 350k cases found this in both the old and the faster line map, slightly less often in the new one. Strict mode never does this.</li>
<li>In absolute terms the saving is small: about 200 characters of tool arguments per task over the 33 tasks of the main and hard rounds ((12,325 &minus; 5,596) / 33, as JSON; some tasks hold several edits). It pays off on big rewrites and repeated edits, not on one-line fixes. The sizes count what the agent writes. In the bake-off both arms read the same text (hashline adds a tag and line numbers, which Claude Code's own Read also shows), but in a real session an agent that also uses the built-in Read out of habit pays for that read twice.</li>
<li>Against the decision rule written before any run (recommend hashline only with 0 silent wrong-line edits in the stale trial), rebase passes the trial itself (0 wrong-line edits there) but not in general: the identical-line case above is a known way to break it, so the advice to use rebase is a judgement, not the rule's verdict. A 4-hex tag can also collide (about 1 in 65,000 changes): a late review built a teammate insert that kept the same tag, and both modes then wrote to the wrong line. Since the 3:17 AM run the tool compares the full text it kept at read time, so a colliding tag is now caught while the server still holds that text (the last 32 per file); strict refuses, rebase maps the edit; a test covers it.</li>
<li>The same late review also found and I fixed: two spellings of one path (<code>a.txt</code> and <code>./a.txt</code>) in one patch silently lost an edit; a message with <code>"params": null</code> stopped the MCP server; the rules hook switched itself off on a broken rules file and checked a multi-file patch as one blob. Each now has a test. A file with mixed line endings used to come back all CRLF after an edit; each kept line now keeps its own ending (20,000 random edits checked against the old path, same lines every time).</li>
</ul></section>
<footer>Built overnight Dec 19-20, 2026. Code, prompts, every payload and the review are in this folder.</footer>
</div>
<script>{{const b=document.getElementById('cp');b.addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText(document.getElementById('mcp').textContent);b.textContent='Copied'}}catch(e){{b.textContent='Select and copy'}}}})}}</script>
</body></html>"""
(R / "index.html").write_text(page)
print("ok", len(page))
