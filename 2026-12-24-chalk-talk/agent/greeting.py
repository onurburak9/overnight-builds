"""Hear what a caller says over your greeting. With LiveKit's defaults those words are lost: see agent/warmup_check.py.

1. Count how often it happens. Changes nothing in the call:

    TalkOver(on_case=lambda c: log.info("talked over the greeting: %s", c)).attach(session)      # before session.start

   voice_greetings_total and voice_greeting_talk_over_total. LiveKit's voice detector still hears the caller while the speech-to-text gets silence, so
   this works with the defaults on. Without a local voice detector (vad=None, or a speech-to-speech model that finds turns itself) it hears nothing. It counts any voice it hears: a radio in the room or the agent's own echo too. Listen to a few cases. If nearly
   every call counts, suspect echo rather than eager callers. Echo shows up at the same moment each time: 0.2 to 0.3 s
   into the greeting in a local room, plus your line's delay (voice_greeting_talk_over_after_seconds, or `after` in a case).

2. Keep the words, without letting a sound stop the greeting:

    session = AgentSession(..., aec_warmup_duration=None, turn_handling={"interruption": {"discard_audio_if_uninterruptible": False}})
    await session.start(...)
    await greet(session, "Hi, this is the clinic. How can I help?")

   The greeting plays to its end. What the caller said meanwhile goes into the history and is answered right after; LiveKit alone keeps the words but
   doesn't answer them until the caller speaks again. What to know before you use it:
   - Nobody can cut the greeting short, so keep it short.
   - Echo the speech-to-text can understand counts as words, and the agent would answer itself. In a quiet room Whisper wrote down most of a greeting
     that came back 40 dB quieter, a streaming Zipformer almost nothing (bench/echo_words.py). So only use it where echo is removed, and listen on staging.
   - The answer doesn't pass through Agent.on_user_turn_completed: LiveKit skips that hook for words said over uninterruptible speech.
   - The setting holds for the whole session: words over any later uninterruptible speech are kept too (and not answered, unless you use greet again).
   - Don't hand off to another agent or call generate_reply yourself while the greeting plays: the words could stay unanswered, or be answered twice.
   - Only for speech-to-text, model, text-to-speech. A speech-to-speech model that finds turns by itself ignores "uninterruptible", so greet refuses it.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from livekit.agents.llm import RealtimeModel
from prometheus_client import Counter, Histogram

logger = logging.getLogger("greeting")
GREETINGS = Counter("voice_greetings", "Calls in which the agent spoke")
OVER = Counter("voice_greeting_talk_over", "Calls in which a voice was heard over the agent's first seconds of speech")
AFTER = Histogram("voice_greeting_talk_over_after_seconds", "How far into the greeting that voice was first heard", buckets=(0.1, 0.4, 0.75, 1, 1.5, 2, 3))


@dataclass
class Case:
    after: float  # seconds into the agent's first speech. 0: a voice was still being heard when it began, or had just stopped


class TalkOver:
    def __init__(self, *, within: float = 3.0, on_case: Callable[[Case], None] | None = None) -> None:
        self.within, self.on_case = within, on_case
        self.case: Case | None = None
        self._session = None
        self._began: float | None = None
        self._speaking = False

    def attach(self, session) -> None:
        self._session = session
        if session.vad is None:
            logger.warning("no local voice detector: TalkOver can't hear a voice over the greeting, so a count of 0 means nothing")
        session.on("agent_state_changed", self._agent)
        session.on("user_state_changed", self._user)

    def _agent(self, ev) -> None:
        self._speaking = ev.new_state == "speaking"
        if self._speaking and self._began is None:
            self._began = ev.created_at
            GREETINGS.inc()
            if self._session.user_state == "speaking":
                self._found(0.0)

    def _user(self, ev) -> None:
        if ev.new_state == "speaking" and self._speaking:
            at = (getattr(ev, "speech_timestamp", None) or ev.created_at) - self._began
            if at < self.within:
                self._found(max(0.0, at))

    def _found(self, after: float) -> None:
        if self.case is None:
            self.case = Case(round(after, 2))
            OVER.inc()
            AFTER.observe(self.case.after)
            if self.on_case:
                self.on_case(self.case)


async def greet(session, text: str, *, late: float = 1.5, most: float = 10.0, **say) -> None:
    """Say the greeting to its end, then answer once whatever the caller said meanwhile. From on_enter or right after session.start.

    late: how long to wait for words the caller has said but the speech-to-text hasn't delivered yet. most: answer after this long even if a noise goes on."""
    activity = getattr(session, "_activity", None)  # an agent's own model wins over the session's
    model = getattr(activity, "llm", None) or session.llm
    if isinstance(model, RealtimeModel) and model.capabilities.turn_detection:
        raise ValueError("greet() can't protect a greeting with a speech-to-speech model that detects turns itself")
    if session.options.aec_warmup_duration or session.options.interruption["discard_audio_if_uninterruptible"]:
        logger.error("greet() loses the caller's words unless the session has aec_warmup_duration=None and discard_audio_if_uninterruptible=False")
    heard = replies = 0
    playing = True
    quiet_at = words_at = 0.0  # when the voice last stopped, when words last came

    def item(ev) -> None:
        nonlocal heard, words_at
        if getattr(ev.item, "role", None) == "user":
            heard += playing
            words_at = time.time()  # a fast transcript comes before the voice counts as stopped, so the turn itself settles it

    def created(ev) -> None:
        nonlocal replies
        replies += not playing

    def state(ev) -> None:
        nonlocal quiet_at
        if ev.old_state == "speaking":
            quiet_at = time.time()

    def words(ev) -> None:
        nonlocal words_at
        words_at = time.time()

    hooks = {"conversation_item_added": item, "speech_created": created, "user_state_changed": state, "user_input_transcribed": words}
    for name, f in hooks.items():
        session.on(name, f)
    try:
        said = session.say(text, allow_interruptions=False, **say)
        await said.wait_for_playout()
        playing, end = False, time.time() + most
        if not heard:
            return  # nothing to answer, or LiveKit answers it when the turn ends
        try:
            await asyncio.wait_for(session.wait_for_idle(), most)
            while quiet_at > words_at and time.time() < min(end, quiet_at + late) and not replies:
                await asyncio.sleep(0.05)  # a voice without words so far
            await asyncio.wait_for(session.wait_for_idle(), max(0.01, end - time.time()))
        except asyncio.TimeoutError:
            pass  # a noise that doesn't stop
        except Exception:
            return  # the call is over
        if not replies:
            try:
                session.generate_reply()
            except RuntimeError as e:
                logger.error("the caller's words over the greeting stay unanswered: %s", e)  # a handoff or a hang-up right now
    finally:
        for name, f in hooks.items():
            session.off(name, f)
