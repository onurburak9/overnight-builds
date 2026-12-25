Hashline patch format. Read the file with hl_read first; use only line numbers you saw.

[PATH#TAG]
PUT N.=M:
+replacement row
+another row

- `[PATH#TAG]`: the header exactly as hl_read printed it (TAG is the 4-hex file tag).
- `PUT N.=M:` replaces lines N to M (inclusive) with the `+` rows. `PUT N:` replaces one line.
- `PUT <N:` inserts before line N; `PUT >N:` inserts after line N; `PUT >$:` appends.
- `CUT N.=M` (or `CUT N`) deletes lines, no body.
- Body rows start with `+`; the rest of the row is written verbatim, indentation included. A lone
  `+` is a blank line. Never send `-` rows or unchanged context rows.
- All numbers refer to the file as you read it, even with several ops in one patch. Ops may not
  overlap. One header per file: put all of a file's ops under its one header (a patch that edits
  two files has two headers).
- After an edit, line numbers below it may move. For the next edit either hl_read again (new tag,
  new numbers) or, if the server says so, keep the tag and numbers from your last read. Never
  mix a new tag with old numbers.
