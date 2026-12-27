# Brief: call_flow (product brief, not a full spec)

We want a small Python 3 module, `call_flow.py` (standard library only), to replay and test the
call logic of our outbound voice agent. It reads one call's event log (JSON Lines) and returns what
the agent did and how the call ended.

```python
def run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2, min_conf=0.6,
             prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
             leave_voicemail=True) -> dict: ...
def summary(result: dict) -> str: ...
```

`lines` is the log as a list of strings. Each event has a time `t` (seconds) and a `type`:
`connect`, `amd` (`result`: human / machine / unknown), `beep`, `user` (`text`, optional `conf`),
`dtmf` (`digit`), `transfer` (`status`: answered / busy / no_answer / failed), `hangup` (the caller
hung up) and `end` (end of the log).

Behaviour we want: after connect, wait for the answering-machine detector (up to `amd_timeout`; if
the person speaks first, they're human). For a machine, wait for the beep (up to `beep_timeout`) and
leave a voicemail (`vm_len` long), unless `leave_voicemail` is off. For a human, greet and ask for
their 4-digit PIN (spoken or keyed); three wrong PINs end the call. Then a menu: billing, cancel,
hours, or an agent (keys 1, 2, 3, 0). Billing goes to the `billing` queue, cancel to `retention`, an
agent to `front_desk`. If a transfer fails, try `front_desk` once before giving up. Prompts last
`prompt_len`; the caller can talk over them, but "uh" / "ok" or low-confidence speech shouldn't
interrupt. On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`. Logs are messy: never crash; record bad lines as
`(line_number, code)` with codes `bad_json`, `bad_t`, `bad_type`, `bad_field`, `out_of_order`,
`after_end`, `before_connect`, `dup_connect`, `stray_transfer`. Skip blank lines and `#` comments.

`run_call` returns a dict with `outcome`, `ended_at`, `hung_up_by`, `amd`, `verified`,
`transferred_to`, `steps`, `actions`, `interrupts`, `retries` and `errors`. Outcomes: `completed`,
`transferred`, `transfer_failed`, `verify_failed`, `voicemail_left`, `voicemail_skipped`,
`abandoned`, `no_answer`, `incomplete`. Steps: `detect`, `verify`, `menu`, `anything_else`,
`transfer`, `vm`. Prompts: `greet_verify`, `retry_verify`, `menu`, `retry_menu`, `hours`,
`goodbye`, `transfer_notice`, `transfer_failed`, `voicemail`. Actions look like
`{"t": 1.0, "do": "say", "prompt": "greet_verify"}`, `{"t": 5.5, "do": "transfer", "to": "billing"}`
and `{"t": 9.0, "do": "hangup"}`. An interrupt is `{"t": t, "prompt": id}`.

`summary` prints this (match the layout):

```
CALL SUMMARY
outcome: transferred -> front_desk
amd: human  verified: yes  retries: 0  interrupts: 2  errors: 1
ended: 9.000  by: -
     t  action    detail
 1.000  say       greet_verify
 2.500  say       menu
 3.500  say       transfer_notice
 5.500  transfer  billing
 6.000  transfer  front_desk
errors:
  line 4: bad_json
```
