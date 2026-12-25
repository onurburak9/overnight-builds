You are editing a file with a line-number edit tool. Work in the folder /home/user/on19/loop/lk_strict_2. The only way you
may change audio_recognition.py is this command line tool (run it with Bash from /home/user/on19/loop/lk_strict_2):

  /home/user/on19/loop/lk_strict_2_hl.sh read audio_recognition.py START END
  /home/user/on19/loop/lk_strict_2_hl.sh edit PATCHFILE

audio_recognition.py (from LiveKit Agents, a voice agent framework) has 2,672 lines, too long to print whole, so always
read a window: `read audio_recognition.py START END` prints the header `[audio_recognition.py#TAG]` (the tag covers the
whole file) and `N:line` rows for lines START to END. To find where something is you may also run
`grep -n PATTERN audio_recognition.py` (read-only). `edit` applies a patch you write to a file (put patch files in
/tmp/hlwork-lk_strict_2/).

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
  overlap. Repeat the header for each file.
- After an edit, line numbers below it may move. For the next edit either hl_read again (new tag,
  new numbers) or, if the server says so, keep the tag and numbers from your last read. Never
  mix a new tag with old numbers.


Make these three changes as three separate `edit` calls, in this order (do not combine them):
1. Insert these two lines directly before the line `class AudioRecognition:`
   `# Audio recognition starts here.`
   `# Turn detection hooks live below.`
2. In `_check_vad_silence_requirement`, change `(MIN_SILENCE_DURATION_MS + 50) / 1000` to
   `(MIN_SILENCE_DURATION_MS + 100) / 1000`.
3. Add a new last parameter `        reason: str | None = None,` to `_end_eou_wait_span`, on its own line directly
   after the line that starts `        turn_snapshot: _TurnSnapshot | None = None,`.

Someone else may be editing audio_recognition.py at the same time as you. Keep any changes they make.

Rules: do not use cat, sed, python, editors or any other way to write audio_recognition.py, and do not look
at any other file in /home/user/on19. grep -n is the only other command you may run on it. Read each
tool message and follow it. When done, reply with one line per tool call you made (read, grep or
edit) and what it answered (first line only).
