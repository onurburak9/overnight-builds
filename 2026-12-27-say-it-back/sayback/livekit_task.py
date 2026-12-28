"""Say It Back as a LiveKit Agents (1.8+) task. No model takes part: speech-to-text -> fixed rules -> text-to-speech.

    result = await SayItBackTask(kind="name", known=names)      # inside another agent's tool or on_enter
    result.value, result.status                                  # "confirmed", "agreed", "matched", "accepted" or "unresolved"

Per-word confidence is used when the speech-to-text plugin gives it (SpeechData.words[i].confidence); without it the doubt score
falls back to which letters sound alike, which finds far fewer mistakes.

    SayItBackTask(kind="digits", length=10, policy="second+ask", second=another_stt)

keep_history=False keeps the read-backs out of the calling agent's history. By default LiveKit copies them there, a wrong first one too, and the
model may later repeat it. Give the model the result yourself if it needs it.

second: another recogniser that hears the same audio. Where the two agree on a complete value (set length=, or known= for names) the
read-back is skipped; where they differ the agent asks about that letter. It costs a second transcription while this task runs, and nothing before or after it.
"""
from __future__ import annotations
import asyncio, logging, math, re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from livekit import rtc
from livekit.agents import AgentTask, StopResponse, llm, stt, utils
from livekit.agents.types import NotGiven
from .flow import Capture, Step, yes_no
from .spoken import parse


# async (what speech-to-text wrote) -> the letters meant, or None. Usually one short model call; see read_with().
Reader = Callable[[str], Awaitable["str | None"]]

READER_PROMPT = """A caller spelled something with an example word for each letter ("P as in Peter"), often a word of their own. Speech-to-text
garbled it, often into sentences ("He is in Peter."). Work out the letter each example word starts with. If a question is shown, the answer is
about one letter, usually one of the two offered. Reply with those letters and digits only, no spaces. If you can't tell, reply NONE.

Transcript: """


def read_with(model: llm.LLM) -> Reader:
    """A reader that asks any LiveKit LLM. It sees only the transcript, never the value held so far."""
    async def read(text: str) -> str | None:
        ctx = llm.ChatContext.empty(); ctx.add_message(role="user", content=READER_PROMPT + text)
        out = ""
        async with model.chat(chat_ctx=ctx) as stream:
            async for chunk in stream:
                if chunk.delta and chunk.delta.content: out += chunk.delta.content
        out = out.strip().upper()
        return None if out == "NONE" or not re.fullmatch(r"[A-Z0-9 ,.-]+", out) else out
    return read


@dataclass
class SaidBack:
    value: str
    status: str
    steps: int
    second: str = ""                 # the second recogniser on the first complete answer: "heard", "missed" (late, silent or broken) or "" (not used). Watch the share of "missed"


class SayItBackTask(AgentTask[SaidBack]):
    def __init__(self, *, late_wait: float = 1.5, reader: Reader | None = None, reader_timeout: float = 2.0, second: stt.STT | None = None,
                 second_wait: float = 1.0, quiet_wait: float = 7.0, max_quiet: int = 2, keep_history: bool = True, **capture) -> None:
        super().__init__(instructions="Collect one value with fixed rules.")
        self._capture = Capture(**capture)
        if self._capture.policy == "keypad": raise ValueError("this task doesn't listen for key presses; use LiveKit's GetDtmfTask, or Capture.on_keypad with your own")
        if self._capture.policy.startswith("second") and second is None: raise ValueError("the second policies need second=, another speech-to-text")
        self._second, self._second_wait = second, second_wait       # how long to wait for it once the turn is over; late or broken means a read-back
        self._second_stream: stt.RecognizeStream | None = None
        self._second_text: list[str] = []
        self._second_state = ""
        self._second_new = asyncio.Event()
        self._frames: list = []              # audio of this turn, for a second recogniser that doesn't stream
        self._reader, self._reader_timeout = reader, reader_timeout
        self._late_wait = late_wait          # a value shorter than expected waits this long for the rest of it
        self._quiet_wait, self._max_quiet = quiet_wait, max_quiet     # nothing heard for this long: ask again, at most max_quiet times in a row; 0 = wait for ever
        self._quiet_count, self._quiet_task = 0, None
        self._keep_history = keep_history    # LiveKit hands the task's lines to the agent that called it, wrong read-backs included and without the caller's "no"
        self._sound_at = 0.0
        self._full: Step | None = None
        self._lock = asyncio.Lock()          # one answer at a time
        self._spoke = False                  # sound since the agent's last line began, whether or not words came of it
        self._words: list = []
        self._held: list[str] = []
        self._held_words: list = []
        self._timer: asyncio.Task | None = None
        self._step: Step | None = None
        self._handle = None
        self._talking = False                # from speech-to-text; with a VAD the session's user_state says it too
        self._steps = 0

    async def on_enter(self) -> None:
        self._speak(self._capture.start())

    async def on_exit(self) -> None:
        if self._timer: self._timer.cancel()
        self._stop_quiet()

    def _speak(self, step: Step) -> None:
        self._step = step; self._steps += 1; self._stop_quiet()
        if step.done:
            if not self.done(): self._end(SaidBack(step.value, step.status, self._steps, self._second_state))
            return
        self._forget_second()
        self._say(step.say)

    def _end(self, result: SaidBack) -> None:
        if not self._keep_history: self._chat_ctx.items.clear()
        self.complete(result)

    def _say(self, text: str) -> None:
        self._handle = self.session.say(text, allow_interruptions=True)
        self._spoke = False
        if self._quiet_wait > 0: self._stop_quiet(); self._quiet_task = asyncio.create_task(self._watch_quiet(self._handle))

    # ---- a caller who says nothing, or whose "yes" was too quiet to be written down ----
    def _stop_quiet(self) -> None:
        if self._quiet_task and self._quiet_task is not asyncio.current_task(): self._quiet_task.cancel()
        self._quiet_task = None

    async def _watch_quiet(self, handle) -> None:
        await handle.wait_for_playout()
        if not handle.interrupted: self._full = self._step                # heard to the end once: a yes over a repeat counts
        now = asyncio.get_running_loop().time; since = started = now()
        while now() - since < (min(2.0, self._quiet_wait) if self._spoke and not self._quiet_count else self._quiet_wait):      # spoke, but nothing was written: ask sooner, once
            await asyncio.sleep(0.1)
            since = max(since, self._sound_at)
            if (self._talking or self.session.user_state == "speaking") and now() - started < self._quiet_wait + 20: since = now()    # still talking (or a stuck signal)
        if self.done(): return
        self._quiet_count += 1
        if self._quiet_count > self._max_quiet: self._end(SaidBack(self._capture.value, "unresolved", self._steps, self._second_state)); return
        self._forget_second(); self._say("Sorry, I didn't hear you. " + self._step.say)

    # ---- the second recogniser ----
    def _forget_second(self) -> None: self._second_text, self._frames = [], []; self._second_new.clear()

    async def _share(self, audio):
        """Pass the caller's audio on, and give the second recogniser the same frames. Its failure never reaches the call."""
        def failed(): logging.getLogger("sayback").warning("second speech-to-text failed; reading back instead", exc_info=True)
        stream = t = None
        async def listen():
            try:
                async for ev in stream:
                    if ev.type == stt.SpeechEventType.FINAL_TRANSCRIPT and ev.alternatives and ev.alternatives[0].text.strip():
                        self._second_text.append(ev.alternatives[0].text.strip()); self._second_new.set()
            except Exception: failed()
        if self._second.capabilities.streaming:
            try: stream = self._second.stream(); t = asyncio.create_task(listen()); self._second_stream = stream
            except Exception: failed(); stream = None
        try:
            async for f in audio:
                if stream and not t.done():
                    try: stream.push_frame(f)
                    except Exception: failed(); t.cancel()
                elif not self._second.capabilities.streaming:
                    self._frames.append(f)
                    if len(self._frames) * f.duration > 60: del self._frames[:len(self._frames) // 4]    # keep the last minute
                yield f
        finally:
            self._second_stream = None
            if t: await utils.aio.cancel_and_wait(t)
            if stream:
                try: await stream.aclose()
                except Exception: failed()

    async def _second_heard(self, first: str) -> str | None:
        """What the second recogniser wrote for this turn, or None when it is late, silent or broken. A miss costs nothing but its use, so it is easy to overlook."""
        c = self._capture
        if not c.policy.startswith("second") or not self._second or c.length and len(self._count(first)) != c.length: return None
        text = await self._second_in_time(first); self._second_state = self._second_state or ("heard" if text else "missed")
        if not text: logging.getLogger("sayback").info("second speech-to-text had nothing after %.1f s; reading back instead", self._second_wait)
        return text

    async def _second_in_time(self, first: str) -> str | None:
        try:
            if not self._second.capabilities.streaming:
                frames, self._frames = self._frames, []
                if not frames: return None
                ev = await asyncio.wait_for(self._second.recognize(rtc.combine_audio_frames(frames)), self._second_wait)
                return ev.alternatives[0].text.strip() or None if ev.alternatives else None
            end = asyncio.get_running_loop().time() + self._second_wait
            if self._second_stream:
                try: self._second_stream.flush()
                except Exception: pass
            while True:                                              # a number may come in pieces: until it is as long as the first one's, or no more comes
                text = " ".join(self._second_text); left = end - asyncio.get_running_loop().time()
                if text and len(self._count(text)) >= len(self._count(first)) or left <= 0: break
                self._second_new.clear()
                try: await asyncio.wait_for(self._second_new.wait(), min(left, 0.3) if text else left)
                except asyncio.TimeoutError: break
            return " ".join(self._second_text) or None
        except asyncio.TimeoutError: return None
        except Exception:
            logging.getLogger("sayback").warning("second speech-to-text failed; reading back instead", exc_info=True); return None

    async def stt_node(self, audio, model_settings):
        if self._second: audio = self._share(audio)
        async for ev in super().stt_node(audio, model_settings):
            if isinstance(ev, stt.SpeechEvent) and ev.type == stt.SpeechEventType.START_OF_SPEECH: self._talking = self._spoke = True; self._sound_at = asyncio.get_running_loop().time()
            if isinstance(ev, stt.SpeechEvent) and ev.type == stt.SpeechEventType.END_OF_SPEECH: self._talking = False; self._sound_at = asyncio.get_running_loop().time()
            if isinstance(ev, stt.SpeechEvent) and ev.type == stt.SpeechEventType.FINAL_TRANSCRIPT and ev.alternatives:
                self._words += list(ev.alternatives[0].words or [])
            if isinstance(ev, stt.SpeechEvent) and ev.type in (stt.SpeechEventType.FINAL_TRANSCRIPT, stt.SpeechEventType.INTERIM_TRANSCRIPT) and ev.alternatives and ev.alternatives[0].text.strip():
                self._spoke = False; self._sound_at = asyncio.get_running_loop().time()      # words came, the turn just isn't over yet: no short wait
            yield ev

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        text = (new_message.text_content or "").strip(); words, self._words = self._words, []
        if text and not self.done(): await self._heard(text, words)
        raise StopResponse()                                       # never let a model answer

    async def _heard(self, text: str, words: list) -> None:
        self._stop_quiet(); self._quiet_count = 0
        if self._timer: self._timer.cancel(); self._timer = None
        async with self._lock:
            if not self.done(): await self._answer(text, words)

    async def _answer(self, text: str, words: list) -> None:
        c = self._capture
        if self._step and self._step.expect == "value":
            self._held.append(text); self._held_words += words
            if c.length and len(self._digits_so_far()) < c.length and self._late_wait > 0:
                self._timer = asyncio.create_task(self._flush_later()); return
            await self._flush(); return
        if self._step and self._step.expect == "yesno" and yes_no(text) and not await self._was_heard():
            self._say("Let me finish. " + self._step.say); return      # they agreed to half a value
        self._speak(c.on_answer(text, read=await self._ask_reader(text)))

    async def _was_heard(self) -> bool:
        """Did the caller hear every character before talking over the read-back? LiveKit cuts an interrupted message to what was played."""
        h = self._handle
        if h is None or not h.interrupted or self._full is self._step: return True
        try: await asyncio.wait_for(h.wait_for_playout(), 1.0)
        except asyncio.TimeoutError: pass
        played = " ".join(m.text_content or "" for m in h.chat_items if m.type == "message")
        played = re.sub(r"^(?:(?:Let me finish|Sorry, I didn't hear you)\. *)+", "", played.strip())      # words that aren't part of the step
        value = re.split(r"[.?!](?=\s|$)", re.sub(r"^(Thanks|Let me finish|Sorry, I didn't hear you)\. ", "", self._step.say))[0]
        return len(re.findall(r"\w+", played)) >= len(re.findall(r"\w+", self._step.say[:self._step.say.index(value) + len(value)]))

    async def _ask_reader(self, text: str) -> str | None:
        shown = self._capture.wants_reader(text) if self._reader else ""
        if not shown: return None
        try: return await asyncio.wait_for(self._reader(shown), self._reader_timeout)
        except Exception: logging.getLogger("sayback").warning("reader failed; using the rules alone", exc_info=True)

    def _digits_so_far(self) -> str:
        return self._count(" ".join(self._held))

    def _count(self, text: str) -> str:
        """Characters of the kind asked for, so "call me at 415" counts as three."""
        if self._capture.kind != "digits": return parse(text)
        v = re.sub(r"\D", "", parse(text, False).replace("O", "0"))
        return v[1:] if self._capture.length == 10 and len(v) == 11 and v[0] == "1" else v

    async def _flush_later(self) -> None:
        await asyncio.sleep(self._late_wait)
        while self._talking or self.session.user_state == "speaking": await asyncio.sleep(0.05)     # still talking
        await asyncio.sleep(0.7)             # time for that turn to finish, which cancels this timer
        self._timer = None
        async with self._lock:
            if self._held and not self.done(): await self._flush()

    async def _flush(self) -> None:
        text, words = " ".join(self._held), self._held_words; self._held, self._held_words = [], []
        read, second = await asyncio.gather(self._ask_reader(text), self._second_heard(text))
        toks = [str(w) for w in words]; conf = [w.confidence for w in words]; joined = " ".join(t.strip() for t in toks)
        if toks and joined == text and not any(isinstance(x, NotGiven) for x in conf):
            lp = [math.log(max(1e-6, float(x))) for x in conf]
            self._speak(self._capture.on_answer(text, [(" " if i else "") + t.strip() for i, t in enumerate(toks)], None, lp, read=read, second=second))
        else:
            self._speak(self._capture.on_answer(text, read=read, second=second))
