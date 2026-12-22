# Research
Pages opened:
- FlowingData, Dec 2 2026, on Heatcheck (https://flowingdata.com/2026/12/02/see-if-nba-basketball-games-are-worth-watching-via-heat-index/): rates every NBA game for competitiveness without revealing scores, by Tyler Fisher. The post doesn't say when in a game to watch.
- worthwatch.in write-up (https://medium.com/@unutranyholas/problem-7af45e91f973): sums win probability changes, maps to percentiles, whole games only.
- inpredictable, Quantifying Excitement (https://inpredictable.substack.com/p/quantifying-excitement): argues for KL divergence over summed absolute movement; matches WikiHoops fan ratings better in 2024-25. We use the same idea ("surprise").
- NBA League Pass help (https://support.watch.nba.com/hc/en-us/articles/360011802673): full replays and condensed games exist; condensed games remove commercial breaks. It doesn't say whether full replays keep them.
- One search for a "when to start watching" tool found none. That is weak evidence, not proof.

Data: sportsdataverse GitHub releases, tag espn_nba_pbp, play_by_play_2022 to 2027.parquet (ESPN play-by-play). Open question: its licence and ESPN's terms, before anything public.

Own checks: halftime in the wall clock has a median of 14.5 to 15.5 minutes every season, against the 15 minute rule, so the stamps are real time.

Added in the 12:17 AM run:
- Bill James, "The Lead Is Safe", Slate 2008 (https://www.slate.com/id/2185975/): the safe lead steps, written about college; one known failure, Duke and North Carolina 1974.
- Squared Statistics, 2016 (https://squared2020.com/2016/12/11/how-safe-is-your-lead-in-the-nba/): 2015-16 NBA, 2 safe leads out of 60,000+ states failed. Our count is per game: 2 lost of 5,168.
- The F5, "Games are too long" (https://thef5.substack.com/p/games-are-too-long): regular-season, no-overtime averages of 2:13:21, 2:14:19, 2:13:36, 2:15:07 for 2021-22 to 2024-25. Ours: 133.5, 134.4, 133.7, 134.8 minutes.
- ESPN scoreboard shape: public test captures in github.com/vasqued2/ha-teamtracker (tests/tt/all.json), which hold one live NBA game (period 2, displayClock "1:38", state "in"), one final and one scheduled. No halftime, overtime or postponed NBA entry there.
- NBA.com live scoreboard shape: github.com/swar/nba_api docs, live/endpoints/scoreboard.md. A possible second source; not used.


## Added in the 4:17 AM run
- https://livekit.com/blog/keep-your-agent-in-the-room-on-reconnect : departure_timeout defaults to 20 seconds, counts only people and not agents, applies to LiveKit Cloud; also close_on_disconnect (default True) for the session itself. So our "finding" is a documented default we hit, not news.
- https://docs.livekit.io/intro/basics/rooms-participants-tracks/rooms/ : says only that the room closes "after a short delay" and doesn't mention agents.
- https://community.livekit.io/t/room-is-closed-when-the-last-non-programmatic-participant-leaves/791 : another developer reports that same gap in the docs (April 2026).
- https://community.livekit.io/t/how-to-retry-a-agent-dispatch-for-inbound-call/1561 : LiveKit staff, July 2026: no built-in retry for agent dispatch; keep spare capacity.
- LiveKit Agents 1.9.6 worker.py, _get_effective_load and _answer_availability: the reason behind the burst refusals.
- Scoreboard captures in ha-teamtracker checked again, all basketball entries: 1 live NBA game parsed right; still no halftime or overtime capture.

## Added in the 3:17 AM run (call.py)
- https://docs.livekit.io/telephony/making-calls/outbound-calls/ : dispatch with metadata, create_sip_participant with wait_until_answered, SipCallError when not answered, delete_room to hang up.
- https://docs.livekit.io/telephony/features/answering-machine-detection/ : LiveKit's own detector handles short greetings without a language model but uses one for the rest; call.py uses fixed rules and a second try instead.
- https://docs.livekit.io/telephony/testing/ : offers no way to test without a phone, hence scripts/call_e2e.py.
- LiveKit Agents 1.9.6 source (installed) for turn hooks, AEC warm-up, server options; LiveKit server room.go and config.go (read by the reviewer) for departure timeout.
