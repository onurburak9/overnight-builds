"""A handoff that survives "okay, thanks" and still stops for "wait, not billing". One file, needs only livekit-agents 1.9.

    from handoff_listen import switch

    @function_tool()
    async def transfer_to_billing(self, ctx: RunContext):
        "Transfer to billing."
        return await switch(ctx, lambda: BillingAgent(chat_ctx=self.chat_ctx))

The tool waits until the announcement ends or is cut off. If the caller spoke, it waits for the transcript. Listening noises and thanks
go through to the next agent. Anything else keeps the first agent, which hears the words and answers, and can transfer again.

Limits. The list below is English. It needs transcripts, so with a realtime model turn on input transcription. "Okay." followed by a pause
and then "wait, not billing" is two remarks: the switch happens on the first. If no transcript has come `patience`
seconds after the caller stops, it counts as a noise and the switch goes ahead: raise it if your speech recogniser is slow.
"""
from __future__ import annotations

import asyncio
import re
import weakref
from collections.abc import Awaitable, Callable

from livekit.agents import Agent, RunContext

# A remark made only of these phrases lets the switch go ahead. Anything else stays with the first agent. Add what your callers say.
GO_ON = """
ok | okay | okey dokey | okey doke | k | alright | all right | right | right on | right you are | sure | sure thing | yes | yeah | yep | yup | aye | uh huh | mhm | mm | mm hmm | mm hm | ah | aw | oh | cheers | ta
thanks | thank you | many thanks | thanks a lot | thanks a million | thanks a bunch | thank you kindly | so much | very much | for your help | for that | for the help | i appreciate it | i appreciate that | appreciate it | appreciate that | much appreciated
great | good | fine | perfect | cool | lovely | brilliant | wonderful | awesome | excellent | fantastic | super | grand | nice | very good | that's great | that's good | that's fine | that's perfect | that's lovely | that's grand | that's right | that's fine by me
that'd be great | that'd be good | that'd be fine | that'd be lovely | that'd be perfect | that would be great | that would be good | that would be fine | that'll be great | that'll be fine | that works | works for me | fine by me | sounds good | sounds great | sounds fine | sounds perfect
no problem | no worries | no rush | no hurry | no trouble | not a problem | at all | please | please do | yes please | go ahead | you go ahead | go on | go on then | go for it | got it | i got it | gotcha | understood | i understand | i see | will do | of course | absolutely | definitely | fair enough
i'll wait | i will wait | i can wait | happy to wait | i'll hold | i will hold | i can hold | happy to hold | i'll hold on | i'll hang on | i'll stay on | i'll stay on the line | i'll be here | i'll be right here | i'm here | i'm not going anywhere | take your time
you're a star | you're the best | you're very kind | you're so kind | you too | have a good day | you have a good day | have a good one | you have a good one | have a nice day | you have a nice day | have a great day | you have a great day
ma'am | sir | love | hon | honey | dear | mate | pal | buddy | man
"""
_GO_ON = {tuple(p.split()) for p in GO_ON.replace("\n", "|").split("|") if p.strip()}
_LONGEST = max(map(len, _GO_ON))
_busy: weakref.WeakSet = weakref.WeakSet()  # sessions with a switch under way


def goes_on(words: str) -> bool:
    """True for "Okay, thanks.", False for anything that may need an answer."""
    words = words.lower().replace("\u2019", "'")
    if "?" in words or any(c.isalnum() and not "a" <= c <= "z" for c in words):
        return False
    said = re.sub(r"[^a-z' ]", " ", words).split()
    fits = [True] + [False] * len(said)  # fits[n]: the first n words are whole phrases from the list
    for n in range(1, len(said) + 1):
        fits[n] = any(fits[n - k] and tuple(said[n - k:n]) in _GO_ON for k in range(1, min(n, _LONGEST) + 1))
    return fits[-1]


async def switch(ctx: RunContext, make: Callable[[], Agent], *, work: Awaitable | None = None, goes_on: Callable[[str], bool] = goes_on,
                 patience: float = 2.0, pause: float = 0.6, at_most: float = 15.0) -> str | None:
    """Switch to make() once the caller has heard the announcement, unless they said something the first agent should answer.

    work: what the tool has to do first, for example a look-up. It is cancelled if the caller needs an answer. Don't await it before
    calling switch(), which would miss what the caller said meanwhile.
    patience: seconds to wait for the transcript after the caller stops.
    pause: seconds of quiet after the announcement before the switch, so a caller who starts just as it ends still counts.
    at_most: seconds after the announcement and the work before it gives up on a caller who never stops talking."""
    session, clock = ctx.session, asyncio.get_running_loop().time
    if session in _busy:  # the model called the tool again while the first call was still waiting
        if asyncio.iscoroutine(work):
            work.close()
        return None
    heard, no, closed = [], asyncio.Event(), asyncio.Event()
    voice = session.user_state == "speaking"

    def words() -> str:
        return " ".join(heard)

    def on_words(ev) -> None:
        if ev.is_final and ev.transcript.strip():
            heard.append(ev.transcript.strip())
            if not goes_on(words()):
                no.set()

    def on_state(ev) -> None:
        nonlocal voice
        voice = voice or ev.new_state == "speaking"

    def on_close(_) -> None:
        closed.set()

    async def announced() -> None:
        if work is not None:
            await work
        await ctx.wait_for_playout()
        start = quiet_since = clock()
        spoke = ctx.speech_handle.interrupted
        while clock() - quiet_since < (patience if spoke and not words() else pause):
            if session.user_state == "speaking":
                quiet_since, spoke = clock(), True
                if clock() - start > at_most:
                    no.set()
            elif words():
                break  # switch before the first agent answers the thanks
            await asyncio.sleep(0.05)
        if ctx.speech_handle.interrupted and not voice and not words():
            no.set()  # interrupted by something the caller typed, which arrives only after this tool

    _busy.add(session)
    session.on("user_input_transcribed", on_words)
    session.on("user_state_changed", on_state)
    session.on("close", on_close)
    waits = [asyncio.ensure_future(announced()), asyncio.ensure_future(no.wait()), asyncio.ensure_future(closed.wait())]
    try:
        await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
        if closed.is_set():
            return None
        if no.is_set():
            return f"Not transferred: the caller spoke first and said {words()!r}. Answer that." if words() else "Not transferred: the caller interrupted."
        waits[0].result()  # raises what `work` raised
        if getattr(session, "_closing", False):  # the caller hung up; "close" comes only after the tools are done
            return None
        session.update_agent(make())
        return None  # no output, so the first agent doesn't speak again
    finally:
        for w in waits:
            w.cancel()
        _busy.discard(session)
        session.off("user_input_transcribed", on_words)
        session.off("user_state_changed", on_state)
        session.off("close", on_close)
