You are editing a file with a line-number edit tool. Work in the folder /home/user/on19/loop/aa_strict. The only way you
may change agent_activity.py is this command line tool (run it with Bash from /home/user/on19/loop/aa_strict):

  /home/user/on19/loop/aa_strict_hl.sh read agent_activity.py START END
  /home/user/on19/loop/aa_strict_hl.sh edit PATCHFILE

agent_activity.py (from LiveKit Agents, a voice agent framework) has 6,518 lines, too long to print whole, so always
read a window: `read agent_activity.py START END` prints the header `[agent_activity.py#TAG]` (the tag covers the whole
file) and `N:line` rows for lines START to END. To find where something is you may also run
`grep -n PATTERN agent_activity.py` (read-only). `edit` applies a patch you write to a file (put patch files in
/tmp/hlwork-aa_strict/).

Hashline patch format. use only line numbers you saw.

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


Make these three changes as three separate `edit` calls, in this order (do not combine them):
1. In the deprecation warning about `min_endpointing_delay and max_endpointing_delay`, change
   `are deprecated, use endpointing instead` to `are deprecated since 1.3, use endpointing instead`.
2. Directly above `def _cancel_false_interruption_timer(self) -> None:` add two comment lines at method indentation:
   `    # false interruption: the user spoke but said nothing; resume the agent's speech`
   `    # after the timeout if no transcript arrives.`
3. In `_text_only`, change the comment `# text simulations run without audio: no STT/TTS/VAD` to
   `# text-only sessions (simulations, chat) run without audio: no STT/TTS/VAD`.

Rules: do not use cat, sed, python, editors or any other way to write agent_activity.py, and do not look
at any other file in /home/user/on19. grep -n is the only other command you may run on it. Read each
tool message and follow it. When done, reply with one line per tool call you made (read, grep or
edit) and what it answered (first line only).
