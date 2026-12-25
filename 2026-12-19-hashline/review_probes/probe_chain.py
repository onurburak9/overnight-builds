import sys; sys.path.insert(0,'/home/user/on19'); sys.path.insert(0,'/home/user/on19/suite')
import harness as h, hashline as hl
# Realistic strict agent: follows FORMAT.md "use the new tag from the result" but keeps line numbers from its one read.
for t in h.TASKS:
    orig, exp = t.original(), t.expected()
    a,b,ops = h._hunks(orig, exp)
    if len(ops) < 2: continue
    text = orig
    for tg,i1,i2,j1,j2 in ops:
        body = "\n".join("+"+x for x in b[j1:j2])
        hdr = {"replace": f"PUT {i1+1}.={i2}:\n{body}", "delete": f"CUT {i1+1}.={i2}"}.get(tg, (f"PUT <{i1+1}:")+"\n"+body)
        try: text = h.apply_hl(text, f"[{t.file}#{hl.file_tag(text)}]\n{hdr}\n", t.file, "strict")
        except h.ApplyError as e: text=None; print(t.id, "refused", e); break
    if text is not None: print(t.id, "ok" if h.same(text,exp) else "SILENT WRONG", "net line delta per hunk:", [ (j2-j1)-(i2-i1) for _,i1,i2,j1,j2 in ops])
