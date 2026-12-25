import sys; sys.path.insert(0,'/home/user/on19')
import hashline as hl
def run(name, f):
    try: print(name, '->', repr(f()))
    except Exception as e: print(name, '-> EXC', type(e).__name__, e)

# 1 rebase with repeated lines: old file has two identical blocks; concurrent insert of a duplicate block above
old = "a\n}\nb\n}\nc\n"
new = "a\n}\nX\n}\nb\n}\nc\n"   # someone inserted 'X\n}' after line 2
sec = hl.parse_patch(f"[f#{hl.file_tag(old)}]\nPUT 4:\n+}} # end b\n")[0]  # edit the '}' after b
run('rebase repeated', lambda: hl.apply_ops(new, sec, 'rebase', old)[0])
# ambiguous: target '}' line 2 in old; new has duplicated
sec2 = hl.parse_patch(f"[f#{hl.file_tag(old)}]\nPUT 2:\n+}} # end a\n")[0]
new2 = "a\n}\nb\n}\nc\n".replace("a\n", "a\n}\nzz\n",1)  # inserted '}' 'zz' after a
run('rebase dup brace', lambda: hl.apply_ops(new2, sec2, 'rebase', old)[0])
# blank-line targets
oldb = "def f():\n    x=1\n\n\ndef g():\n    y=2\n"
newb = "def f():\n    x=1\n\n\n\ndef g():\n    y=2\n"  # extra blank line added
secb = hl.parse_patch(f"[f#{hl.file_tag(oldb)}]\nCUT 4\n")[0]
run('rebase cut blank', lambda: hl.apply_ops(newb, secb, 'rebase', oldb)[0])
# 2 blank row inside body silently dropped
p = f"[f#{hl.file_tag(oldb)}]\nPUT 2:\n+    x=1\n\n+    z=3\n"
run('blank body row', lambda: hl.apply_ops(oldb, hl.parse_patch(p)[0])[0])
# 3 trailing newline
nt = "a\nb"
run('no trailing nl append', lambda: hl.apply_ops(nt, hl.parse_patch(f"[f#{hl.file_tag(nt)}]\nPUT >$:\n+c\n")[0])[0])
run('cut all', lambda: hl.apply_ops("a\n", hl.parse_patch(f"[f#{hl.file_tag('a\n')}]\nCUT 1\n")[0])[0])
run('empty file append', lambda: hl.apply_ops("", hl.parse_patch(f"[f#{hl.file_tag('')}]\nPUT >$:\n+x\n")[0])[0])
run('empty file insert <1', lambda: hl.apply_ops("", hl.parse_patch(f"[f#{hl.file_tag('')}]\nPUT <1:\n+x\n")[0])[0])
# 4 CRLF
cr = "a\r\nb\r\nc\r\n"
run('crlf edit', lambda: hl.apply_ops(cr, hl.parse_patch(f"[f#{hl.file_tag(cr)}]\nPUT 2:\n+B\n")[0])[0])
run('crlf vs lf same tag', lambda: hl.file_tag(cr)==hl.file_tag(cr.replace('\r\n','\n')))
# lone CR in content
run('lone CR', lambda: hl.apply_ops("a\rb\nc\n", hl.parse_patch(f"[f#{hl.file_tag('a\rb\nc\n')}]\nPUT 3:\n+C\n")[0])[0])
# 5 overlap/order
t="1\n2\n3\n4\n"
T=hl.file_tag(t)
run('before3+after2', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT <3:\n+x\nPUT >2:\n+y\n")[0])[0])
run('after2+replace3', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT >2:\n+y\nPUT 3:\n+III\n")[0])[0])
run('before3+cut3', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT <3:\n+y\nCUT 3\n")[0])[0])
run('after3+cut3', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT >3:\n+y\nCUT 3\n")[0])[0])
run('after4+append', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT >$:\n+z\nPUT >4:\n+y\n")[0])[0])
run('two appends', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT >$:\n+z\nPUT >$:\n+w\n")[0])[0])
run('cut2 + before3 (adjacent)', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nCUT 2\nPUT <3:\n+y\n")[0])[0])
run('PUT 0', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT 0:\n+y\n")[0])[0])
run('PUT >0', lambda: hl.apply_ops(t, hl.parse_patch(f"[f#{T}]\nPUT >0:\n+y\n")[0])[0])
# 6 two sections same file in one payload
store = hl.Store('strict'); files={'f':t}
store.read('f', t)
run('two sections same path', lambda: (store.edit(f"[f#{T}]\nPUT 1:\n+ONE\n[f#{T}]\nPUT 4:\n+FOUR\n", files.get, files.__setitem__), files['f'])[1])
# 7 rebase with insert anchored at line whose neighbour got new lines
o="a\nb\nc\n"; n="a\nNEW\nb\nc\n"
run('rebase after1 with insert between', lambda: hl.apply_ops(n, hl.parse_patch(f"[f#{hl.file_tag(o)}]\nPUT >1:\n+x\n")[0], 'rebase', o)[0])
# 8 rebase: content moved (block swapped) still 'equal'
o="def a():\n    return 1\n\ndef b():\n    return 2\n"
n="def b():\n    return 2\n\ndef a():\n    return 1\n"
run('rebase swap', lambda: hl.apply_ops(n, hl.parse_patch(f"[f#{hl.file_tag(o)}]\nPUT 2:\n+    return 11\n")[0], 'rebase', o)[0])
# 9 path with '#'
run('hash in path', lambda: [(s.path,s.tag) for s in hl.parse_patch("[a#b.py#abcd]\nCUT 1\n")])
# 10 body row that is a header inside body? (no + ) e.g. a '-' row
run('minus row', lambda: hl.parse_patch(f"[f#{T}]\nPUT 1:\n-1\n+x\n"))
