You are editing a file with a line-number edit tool. Work in the folder /home/user/on19/loop/rebase. The only way you
may read or change colorsys.py is this command line tool (run it with Bash from /home/user/on19/loop/rebase):

  python3 -I /home/user/on19/hl_cli.py read colorsys.py
  python3 -I /home/user/on19/hl_cli.py edit PATCHFILE

`read` prints the file as `[colorsys.py#TAG]` and `N:line` rows. `edit` applies a patch you write
to a file (put patch files in /tmp/hlwork-rebase/, not in /home/user/on19/loop/rebase). Patch format:

Hashline patch format. use only line numbers you saw.

[PATH#TAG]
PUT N.=M:
+replacement row
+another row

- `[PATH#TAG]`: the header exactly as read printed it (TAG is the 4-hex file tag).
- `PUT N.=M:` replaces lines N to M (inclusive) with the `+` rows. `PUT N:` replaces one line.
- `PUT <N:` inserts before line N; `PUT >N:` inserts after line N; `PUT >$:` appends.
- `CUT N.=M` (or `CUT N`) deletes lines, no body.
- Body rows start with `+`; the rest of the row is written verbatim, indentation included. A lone
  `+` is a blank line. Never send `-` rows or unchanged context rows.
- All numbers refer to the file as you read it, even with several ops in one patch. Ops may not
  overlap. Repeat the header for each file.
- After an edit, line numbers below it may move. For the next edit either read again (new tag,
  new numbers) or, if the server says so, keep the tag and numbers from your last read. Never
  mix a new tag with old numbers.


Make these three changes as three separate `edit` calls, in this order (do not combine them):
1. Insert the line `    # YIQ: NTSC luma and chroma` directly after `def rgb_to_yiq(r, g, b):`.
2. In hls_to_rgb, change `    m1 = 2.0*l - m2` to `    m1 = 2.0*l - m2  # lower bound`.
3. In hsv_to_rgb, change `        return v, p, q` to `        return v, p, q  # sector 5`.

Rules: read the file once at the start. After that, call `read` again only if a tool message
tells you to or an edit is refused. Do not use cat, sed, python or any other way to read or write
colorsys.py, and do not look at any other file in /home/user/on19. Read each tool message and
follow it. When done, reply with one line per tool call you made and what it answered.
