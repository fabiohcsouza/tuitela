"""alt+r: speak, and what you said is added to the field for you to read before it is sent."""

from __future__ import annotations

from tuitela import fx

from ..agent.voice import Heard, Recording, drop, record, recorder, write_down, writer
from .state import Chat

NO_RECORDER = "speaking needs pw-record or arecord installed"
NO_WRITER = "speaking needs a provider that writes speech down: OpenAI or Groq (alt+c)"


def can_speak(m: Chat) -> bool:
    return bool(recorder()) and writer(m.providers) is not None


def cmd_voice(m: Chat):
    """Start recording, or stop and write it down."""
    if m.hearing:
        return m
    provider = writer(m.providers)
    if m.voice is not None:
        if provider is None:  # removed meanwhile
            drop(m.voice)
            return m.set(voice=None), fx.toast(NO_WRITER, "warning")
        return m.set(voice=None, hearing=True), write_down(m.voice, provider)
    if not recorder() or provider is None:
        return m, fx.toast(NO_WRITER if recorder() else NO_RECORDER, "warning")
    return m.set(hearing=True), record


def recording(m: Chat, msg: Recording) -> Chat:
    return m.set(voice=msg, hearing=False)


def heard(m: Chat, msg: Heard):
    m = m.set(hearing=False)
    if msg.error or not msg.text:
        return m, fx.toast(msg.error or "nothing was heard", "warning")
    before = m.draft.value
    gap = " " if before and not before[-1].isspace() else ""
    return m.set(draft=m.draft.set_text(before + gap + msg.text), menu=0, hist_pos=-1), fx.focus("draft")
