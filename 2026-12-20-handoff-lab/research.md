# Research (Night of 2026-12-20)

Pages opened tonight:

- LiveKit docs, WarmTransferTask (https://docs.livekit.io/agents/prebuilt/tasks/warm-transfer.md):
  caller hears hold music (`hold_audio`, default `BuiltinAudioClip.HOLD_MUSIC`) and the caller's I/O is
  disabled during the transfer; a separate room for the human, dialed over SIP; the human agent gets
  tools `connect_to_caller`, `decline_transfer` (with reason) and `voicemail_detected`; `ringing_timeout`
  seconds; on no answer the task completes with a `ToolError` and the caller's conversation resumes;
  if the caller hangs up mid-transfer the human hears a message (`callerHangupInstruction` in Node, a
  default in Python). Returns `WarmTransferResult(human_agent_identity)`. Python: `beta.workflows`.
  The doc does not say what happens on decline or dial failure, or how the summary is produced.
- LiveKit docs, Agent-assisted transfer (https://docs.livekit.io/telephony/features/transfers/warm.md):
  manual flow: `set_audio_enabled(False)` on caller I/O, consult room via `rtc.Room()`,
  `create_sip_participant(... wait_until_answered=True)`, the TransferAgent gets the chat context as
  `Customer:` / `Assistant:` lines in its instructions and summarizes; `move_participant` into the
  caller's room. Failure cases named: manager unavailable, no answer (example uses 30 s), denies,
  redirects. Caveat: you must track caller states (active, escalated, inactive) and manager states
  (inactive, summarizing, merged, failed) yourself.
- LiveKit agents example README, warm-transfer (https://cdn.jsdelivr.net/gh/livekit/agents@main/examples/warm-transfer/README.md):
  Twilio variant retries once only on caller-ID rejection (21210/21212); "Transport timeouts and
  unrelated errors never trigger a second dial"; "Cancellation and ringing timeouts return promptly
  while cleanup continues in the background"; "Provider failure or worker shutdown can still prevent
  cleanup." (A stored copy dated Dec 1.)
- LiveKit docs, Transfers overview (https://docs.livekit.io/telephony/features/transfers.md): cold =
  SIP REFER, the caller's LiveKit session closes; warm = agent stays to give context and handle
  failures.

What this means for the spec:
- The brief is generated from the full chat context by a second agent, spoken to the human on the
  consult leg. Nothing in the docs gates the brief on a live-human check before speaking; the
  `voicemail_detected` tool exists for the transfer agent to call, which means the brief can already
  have started. That is invariant I4.
- Cleanup "continues in the background" and can fail on worker shutdown: invariant I3 and the agent
  restart event are real concerns, not invented ones.
- Timing knobs to expose: ringing timeout (30 s in the example), hold audio on/off.
