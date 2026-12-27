"""A program that speaks ACP: JSON-RPC, one message in each line, over its input and output."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import signal
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

from ..providers import ENV_KEY, Provider, command_words
from ..sandbox import session_bus, with_bus, without_state

LINE_BYTES = 32 * 1024 * 1024  # of one message: it can have a whole file
ERROR_BYTES = 4_000  # kept of what the program writes about its errors
ERROR_SHOWN = 500  # characters of them
START_SECONDS = 30.0  # to answer the first messages
BUS_SECONDS = 5.0
END_SECONDS = 2.0
POLL = 0.02
NOT_FOUND = -32601  # JSON-RPC: there is no such method
SIGN_IN = -32000  # ACP: it needs a login
BUS_PROXY = "xdg-dbus-proxy"
KEYRING = "org.freedesktop.secrets"


class AgentError(Exception):
    """What went wrong with the other agent, in words for the person."""


Asked = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any] | None]]  # None: it does not know this request
Heard = Callable[[str, dict[str, Any]], None]


async def _refuse(_method: str, _params: dict[str, Any]) -> None:
    return None


def _ignore(_method: str, _params: dict[str, Any]) -> None:
    return None


class Client:
    def __init__(self, name: str, process: asyncio.subprocess.Process) -> None:
        self.name, self.process = name, process
        self.asked: Asked = _refuse  # answers what the agent asks
        self.heard: Heard = _ignore  # gets what it tells
        self.waiting: dict[int, asyncio.Future] = {}
        self.last = 0
        self.errors = b""
        self.answers: set[asyncio.Task] = set()  # requests of the agent the person did not answer yet
        self.readers = (asyncio.ensure_future(self._read()), asyncio.ensure_future(self._read_errors()))

    # ------------------------------------------------------------ out

    def _send(self, **message: Any) -> None:
        if self.process.stdin is not None and not self.process.stdin.is_closing():
            self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")

    def tell(self, method: str, **params: Any) -> None:
        self._send(method=method, params=params)

    async def call(self, method: str, *, seconds: float | None = START_SECONDS, **params: Any) -> dict[str, Any]:
        """The answer. `seconds` None: however long it takes."""
        if self.readers[0].done():
            raise await self._gone()
        self.last += 1
        future = self.waiting[self.last] = asyncio.get_running_loop().create_future()
        self._send(id=self.last, method=method, params=params)
        try:
            answer = await asyncio.wait_for(future, seconds)
        except asyncio.TimeoutError:
            raise AgentError(f"{self.name} did not answer in {seconds:g} seconds ({method})") from None
        if answer is None:
            raise await self._gone()
        if "error" in answer:
            raise self._refused(answer["error"])
        result = answer.get("result")
        return result if isinstance(result, dict) else {}

    def _refused(self, error: Any) -> AgentError:
        said = error if isinstance(error, dict) else {"message": error}
        if said.get("code") == SIGN_IN:
            return AgentError(f"{self.name} needs you to sign in: run it once in a terminal")
        return AgentError(f"{self.name}: {said.get('message')}")

    async def _gone(self) -> AgentError:
        with contextlib.suppress(asyncio.TimeoutError):  # the last it wrote may still be on the way
            await asyncio.wait_for(asyncio.shield(self.readers[1]), END_SECONDS)
        said = self.errors.decode("utf-8", errors="replace").strip()[-ERROR_SHOWN:]
        return AgentError(f"{self.name} ended" + (f": {said}" if said else ""))

    # ------------------------------------------------------------ in

    async def _read(self) -> None:
        try:
            while line := await self.process.stdout.readline():
                with contextlib.suppress(ValueError):  # not a message: some programs also write notes there
                    message = json.loads(line)
                    if isinstance(message, dict):
                        self._received(message)
        except ValueError as e:  # a line over the limit
            self.errors = f"a message was too long ({e})".encode()
        finally:
            for future in self.waiting.values():
                if not future.done():
                    future.set_result(None)

    async def _read_errors(self) -> None:
        while part := await self.process.stderr.read(ERROR_BYTES):
            self.errors = (self.errors + part)[-ERROR_BYTES:]

    def _received(self, message: dict[str, Any]) -> None:
        method, params = message.get("method"), message.get("params")
        if method is None:
            future = self.waiting.pop(message.get("id"), None)
            if future is not None and not future.done():
                future.set_result(message)
            return
        params = params if isinstance(params, dict) else {}
        if "id" not in message:  # an id can be 0
            self.heard(str(method), params)
            return
        task = asyncio.ensure_future(self._answer(message["id"], str(method), params))
        self.answers.add(task)
        task.add_done_callback(self.answers.discard)

    async def _answer(self, id: Any, method: str, params: dict[str, Any]) -> None:
        try:
            result = await self.asked(method, params)
        except Exception as e:  # noqa: BLE001 - the agent would wait for ever
            self._send(id=id, error={"code": -32603, "message": type(e).__name__})
            return
        if result is None:
            self._send(id=id, error={"code": NOT_FOUND, "message": f"not here: {method}"})
        else:
            self._send(id=id, result=result)

    async def close(self) -> None:
        for task in (*self.answers, *self.readers):
            task.cancel()
        await asyncio.gather(*self.answers, *self.readers, return_exceptions=True)
        await _end(self.process)


async def _end(process: asyncio.subprocess.Process) -> None:
    """The program and what it started."""
    with contextlib.suppress(ProcessLookupError):
        if os.name == "nt":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
    await process.wait()


@contextlib.asynccontextmanager
async def _keyring(prefix: tuple[str, ...]) -> AsyncIterator[tuple[str, ...]]:
    """The prefix with a bus of the session that reaches only the keyring: through the whole one a program could start
    another outside the sandbox."""
    program = shutil.which(BUS_PROXY)
    if program is None:
        raise AgentError(f"to reach the keyring it needs {BUS_PROXY}, which is not installed")
    with tempfile.TemporaryDirectory() as folder:
        socket = Path(folder) / "bus"
        proxy = await asyncio.create_subprocess_exec(
            program, f"unix:path={session_bus()}", str(socket), "--filter", f"--talk={KEYRING}",
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True)
        try:
            for _ in range(int(BUS_SECONDS / POLL)):
                if socket.exists() or proxy.returncode is not None:
                    break
                await asyncio.sleep(POLL)
            if not socket.exists():
                raise AgentError(f"{BUS_PROXY} did not start")
            yield with_bus(prefix, socket)
        finally:
            await _end(proxy)


@contextlib.asynccontextmanager
async def started(provider: Provider) -> AsyncIterator[Client]:
    """The program of this agent, for as long as the block lasts."""
    words = command_words(provider.url)
    if shutil.which(words[0]) is None:
        raise AgentError(f"{words[0]} is not installed")
    async with contextlib.AsyncExitStack() as stack:
        prefix = without_state(ends=True)
        env = {name: value for name, value in os.environ.items() if name != ENV_KEY}
        if provider.keyring and prefix and session_bus().exists():
            prefix = await stack.enter_async_context(_keyring(prefix))
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={session_bus()}"
        # outside the project, as an MCP server (mcp.py): npx looks first in the folder it starts in
        process = await asyncio.create_subprocess_exec(
            *prefix, *words, cwd=Path.home().anchor, env=env, limit=LINE_BYTES, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=os.name != "nt")
        client = Client(provider.name, process)
        stack.push_async_callback(client.close)
        yield client
