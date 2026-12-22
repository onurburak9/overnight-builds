# LiveKit notes from building the phone version

Measured Dec 22, 2026 on one local LiveKit server 1.14.1 with LiveKit Agents 1.9.6 (Python), on a 2-core machine. Not run on LiveKit Cloud. Both scripts need a test project: agents registered without a name get sent into their rooms.

## 1. An idle agent can refuse calls that arrive together
`scripts/burst.py`: one agent, production defaults, nothing running, load pinned at 0.05. Each cell is how many calls had an agent 2 seconds later, over three tries unless it says otherwise.

| Calls at the same moment | Defaults (2 warm processes) | 12 warm processes | Defaults, re-send if no agent after 1 s |
| --- | --- | --- | --- |
| 1 | 1, 1, 1 | | |
| 2 | 2, 2, 2 | | |
| 3 | 3, 3, 2 | | |
| 5 (19 tries) | mostly 2: 51 of 95 calls taken, all five in only 3 tries | 5, 5, 5 | 5, 5, 5 |
| 8 | 2, 6, 4 | 8, 8, 8 | 8, 8, 8 |
| 5, spread 0.2 s apart | 5, 5, 5 | | |

**Why.** While an agent has no running job it can't tell what a job costs, so it counts each one it has just accepted as `load_threshold / num_idle_processes` (0.7 / 2 here). Two pending jobs fill it up and it answers "not available" to the rest. Once a job is running it uses the machine's load divided by the number of running jobs, which is usually far less, so how many get in depends on timing. A separate script got 2, 5, 2, 2 and 2 of 5. See `_get_effective_load` in the package's worker.py. `num_idle_processes` defaults to the number of cores the container may use (2 here; the older `ServerOptions` stops at 4).

**What the caller sees.** `create_dispatch` succeeds, no error is raised, and no agent comes. Separately, 4 calls sent while the agent reported itself full were still without one 20 seconds after it had freed up; dispatching again worked, 4 of 4. LiveKit staff said the same in July 2026: "There is no built-in retry mechanism for agent dispatch" (https://community.livekit.io/t/how-to-retry-a-agent-dispatch-for-inbound-call/1561).

**How many warm processes?** Second session, a fresh machine, 8 tries per cell:

| Warm processes | 5 calls at once: all taken in | fewest taken | 8 calls at once: all taken in | fewest taken |
| --- | --- | --- | --- | --- |
| 2 (default here) | 1 of 8 tries | 2 | 7 of 8 | 2 |
| 4 | 5 of 8 | 4 | 5 of 8 | 4 |
| 6 | 8 of 8 | 5 | 8 of 8 | 8 |
| 8 | 8 of 8 | 5 | 8 of 8 | 8 |

The fewest taken matches the formula above: an idle agent can always hold about as many pending calls as it has warm processes, and anything beyond that is luck. So 6 taking all 8 is luck in timing, not a promise. These four ran side by side on one server. The defaults run alone took 21 of 40 calls at five at once and 37 of 64 at eight, in line with the 51 of 95 above.

**What fixes it.** Set `num_idle_processes` to at least the largest burst one agent should take, with room to spare: the room for a burst shrinks as the machine's load rises (12 warm, load at 0.3, 12 calls: 7, 12 and 9 taken). Each warm process costs memory. Or, where you dispatch yourself, check the room for an agent after a second and re-send if there is none: delete the old dispatch first. burst.py's `retry` mode does this; nobody needed more than 2 tries.

**Two agents hurt much less.** Same defaults, two agents: 5 calls gave 4 and 4 on the first burst after starting, then 5 of 5 eight times; 8 calls gave 8 of 8 eight times. When one refuses, the server asks the other, though it can still lose one.

**It isn't only `create_dispatch`.** With the agent named in the room's own settings (`create_room(agents=[...])`), 5 at once gave 26 of 45 calls an agent over 9 tries.

**Not tested.** Inbound phone calls through a dispatch rule, and a job slow enough to start that a re-send could bring two agents. With `python agent.py dev` the threshold is off, so you won't see this while developing.

## 2. A waiting agent doesn't keep its room open
`scripts/room_closes.py`: the caller leaves, the agent stays.

| Room | What happened |
| --- | --- |
| All defaults | closed after 20 s |
| `empty_timeout=600` | closed after 20 s |
| `departure_timeout=600` at create_room | open when we stopped looking (45 s) |
| `departure_timeout=600` in the caller's token | open at 45 s |
| Defaults, an ordinary participant waiting in place of the agent | open at 45 s |

A documented default, for Cloud too: https://livekit.com/blog/keep-your-agent-in-the-room-on-reconnect. It matters for anything that waits after a hang-up: call-backs, follow-up work, a reconnect.

## 3. The first 3 seconds can't be interrupted
With the default `aec_warmup_duration`, an early "okay, got it" is lost. call.py turns it off, because a phone line has no speaker echo of ours to learn.
