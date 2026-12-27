"""Speaking instead of typing: a program of your system records, and a provider you added writes it down. What you say
goes only to that provider, and the recording is deleted right after."""

from __future__ import annotations

import json
import shutil
import signal
import subprocess  # nosec B404 - a fixed list of recorders, never a shell
import tempfile
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .providers import Provider, url_error, without_key
from .store import state_dir

WRITERS = {"openai": "gpt-transcribe", "groq": "whisper-large-v3-turbo"}  # provider: its model for this
RECORDERS = (  # each writes a WAV, one channel at 16 kHz: what the models take, and small
    ("pw-record", "--rate", "16000", "--channels", "1"),
    ("arecord", "-q", "-f", "S16_LE", "-r", "16000", "-c", "1"),
)
MAX_BYTES = 25_000_000  # what the services take: about 13 minutes
STOP_SECONDS = 3
WRITE_SECONDS = 60

_kept: dict[Path, Recording] = {}  # those not deleted yet: the chat can close before its screen knows of one


@dataclass(frozen=True)
class Recording:
    process: Any
    path: Path


@dataclass(frozen=True)
class Heard:
    text: str = ""
    error: str = ""


@lru_cache(maxsize=1)  # the screen asks at each frame
def recorder() -> tuple[str, ...]:
    """The command that records here, without the name of the file; empty when none is installed."""
    return next((words for words in RECORDERS if shutil.which(words[0])), ())


def writer(providers: tuple[Provider, ...]) -> Provider | None:
    """The first of your providers that writes speech down."""
    return next((p for p in providers if p.id in WRITERS), None)


def record() -> Recording | Heard:
    """Cmd: start recording."""
    state_dir().mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="voice-", dir=state_dir()))  # out of the sight of the agent's commands
    path = folder / "speech.wav"
    try:
        process = subprocess.Popen([*recorder(), str(path)], stdin=subprocess.DEVNULL,  # noqa: S603  # nosec B603
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        folder.rmdir()
        return Heard(error=f"could not record: {e}")
    _kept[path] = Recording(process, path)
    return _kept[path]


def end(recording: Recording) -> None:
    process = recording.process
    if process.poll() is None:
        process.send_signal(signal.SIGINT)  # as ctrl+c: it writes the size in the file before it leaves
    try:
        process.wait(STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def drop(recording: Recording) -> None:
    end(recording)
    shutil.rmtree(recording.path.parent, ignore_errors=True)
    _kept.pop(recording.path, None)


def drop_all() -> None:
    """Before the chat closes: nothing goes on recording, and no recording stays."""
    for recording in tuple(_kept.values()):
        drop(recording)


def _form(model: str, audio: bytes) -> tuple[bytes, str]:
    """(body, content type) of a form with the name of the model and the file."""
    mark = uuid.uuid4().hex
    head = (f'--{mark}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{model}\r\n--{mark}\r\n'
            'Content-Disposition: form-data; name="file"; filename="speech.wav"\r\nContent-Type: audio/wav\r\n\r\n')
    return head.encode() + audio + f"\r\n--{mark}--\r\n".encode(), f"multipart/form-data; boundary={mark}"


def _written(audio: bytes, provider: Provider) -> str:
    if url_error(provider.url) is not None:
        raise ValueError("the address of the provider is not valid")
    body, kind = _form(WRITERS[provider.id], audio)
    request = urllib.request.Request(f"{provider.base}/audio/transcriptions", data=body,  # noqa: S310 - checked above
                                     headers={"User-Agent": "tuitela-chat", "Content-Type": kind})
    request.add_unredirected_header("Authorization", f"Bearer {provider.key}")
    with urllib.request.urlopen(request, timeout=WRITE_SECONDS) as resp:  # noqa: S310  # nosec B310
        return str(json.load(resp)["text"]).strip()


def write_down(recording: Recording, provider: Provider):
    """Cmd: stop recording and get the text."""

    def run() -> Heard:
        try:
            end(recording)
            audio = recording.path.read_bytes()
            if len(audio) > MAX_BYTES:
                return Heard(error="too long: speak for less than 13 minutes")
            return Heard(_written(audio, provider))
        except urllib.error.HTTPError as e:
            return Heard(error=f"{provider.name} answered HTTP {e.code}")
        except Exception as e:  # noqa: BLE001 - whatever failed, you can still type
            return Heard(error=without_key(f"{type(e).__name__}: {e}", provider.key))
        finally:
            drop(recording)

    return run
