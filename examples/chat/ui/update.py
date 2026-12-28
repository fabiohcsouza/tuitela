"""Chat update: one handler per message, with the tuitela decorators."""

from __future__ import annotations

import time
from functools import partial
from pathlib import Path

from explorer.update import DISK_LOOK
from explorer.update import update as explorer_update

from tuitela import Change, Click, Key, Scroll, SetLook, fx, set_at

from ..agent.background import CommandSeen
from ..agent.bridge import Ask, Changed, Delivered, Drawn, GoalMet, LoopSaid, ServerSeen, Shortened, Traced
from ..agent.fetched import Fetched
from ..agent.hands import WhoWorks
from ..agent.home import ArchiveChat, HomeLoaded, LookAtTasks, NewChat, RenameChat
from ..agent.machine import Machine, ServerStopped
from ..agent.mail import Mailed, MailWaiting, Reported, WhoIsOpen, look_at_mail
from ..agent.models import ModelsFailed, ModelsLoaded
from ..agent.project import look
from ..agent.reaper import guard_command
from ..agent.resume import OpenLoaded, OpenSeen
from ..agent.skills import called
from ..agent.store import Archived, NotSaved, SessionFailed, SessionLoaded, save_prompt
from ..agent.stream import STOPPED, Compacted, Delta, Done, Failed, Planned, Thought, ToolCall, ToolResult, WentOn
from ..agent.tasks import NewTask, TaskAssigned, TaskEnded, TaskSaid
from ..agent.terminal import LookAtTerminal
from ..agent.tree.make import leave
from ..agent.tree.place import TreeKept, TreeMade, project_of
from ..agent.upkeep import Reviewed
from ..agent.usage import UsageLoaded, UsedNow
from ..agent.vault import Saved, Unsaved
from ..agent.voice import Heard, Recording
from .archive import archive_wanted, archived
from .bench.update import (
    Closed,
    OpenFile,
    after_close,
    agent_wrote,
    cmd_files,
    edit_marked,
    files_path,
    follow_disk,
    open_picked,
    pick_file,
)
from .board.view import cmd_board
from .chats import (
    blank,
    cmd_chats,
    cmd_new,
    cmd_project,
    elsewhere,
    moved_to,
    new_run,
    new_talk,
    next_chat,
    open_chat,
    previous_chat,
    restored,
    tree_kept,
    tree_made,
)
from .commands import (
    autosave,
    cmd_clear,
    cmd_focus,
    complete,
    menu_items,
    on_menu_key,
    run_command,
    setting_changed,
    skill_asked,
    toggle_entry,
    toggle_raw,
)
from .config import (
    BOARD_KEY,
    CONTINUE_KEY,
    DEBUG_KEY,
    FILES_KEY,
    FOCUS_KEY,
    MENU_ROWS,
    SIDE_CHAT_KEY,
    TERMINAL_KEY,
)
from .connect import models_failed, models_loaded, need_model, unsaved
from .crew import short_model
from .debug import cmd_debug, traced
from .draft import cleaner, message, used_pastes
from .entries import call_of, drawn, joined, latest
from .fetched import fetched
from .goals import after_turn, goal_met
from .goals import ended as goals_ended
from .home import chat_wanted, cmd_home, home_loaded, look_at_tasks, naming_chats, rename_wanted, who_works
from .intro import end_intro
from .jobs import LOOK_REPORTS, bring_reports, job_wanted
from .loop import LOOK, after_run, look_at_loops, loop_said, run_stopped
from .machine import LOOK_EVERY, look_again, looked, server_stopped
from .mail import mail_waiting, mailed, reported, who_is_open
from .mode import next_mode
from .palette import Chosen, open_palette, run_option
from .pasted import marker_clicked, show_pasted
from .plan import current_step
from .queue import SEND_KEY, delivered, flush, send_now, synced
from .report import answer_for
from .requests import request_dialog, settle
from .resume import KEEP_EVERY, RESUME_EVERY, Keeping, keep_now, open_loaded, open_seen, resume_next
from .settings.page import (
    PROVIDERS,
    RULES,
    TOOLS,
    VARIABLES,
    cmd_memory,
    cmd_settings,
    open_settings,
    read_again,
)
from .settings.rows import cmd_look
from .settings.update import settings
from .side.talk import cmd_side
from .side.update import follow_up, side
from .state import HEARD_EVERY, Chat, Edit, Entry, Talk, Task
from .tasks import (
    agent_said,
    assigned,
    command_seen,
    ended,
    follow_command,
    lasted,
    look_at_commands,
    settle_agents,
)
from .terminal import CommandOver, ShellReady, cmd_terminal, command_over, look_at_terminal, shell_ready, wake
from .tidy import reviewed, tend
from .tools import known_servers
from .turns import keep_going
from .usage import charge, not_saved, usage_loaded, used
from .voice import cmd_voice, heard, recording

MAX_PROMPTS = 500
KEY_HIDDEN = "Your message had a key: the agent got it masked. alt+v keeps one for its commands."
# what a tool of an answer already dropped waits for: nothing
ANSWERED_NONE = NewChat, NewTask, LookAtTerminal, ArchiveChat, RenameChat, LookAtTasks
COMMAND_POLL = 2.0  # seconds between two looks at the background commands

update = Keeping()


@update.on((Key, Click), when="playing_intro")
def skip_intro(m: Chat, msg):
    """Any key or click ends the animation; ctrl+c still reaches its own handler."""
    return None if isinstance(msg, Key) and msg.name == "ctrl+c" else end_intro(m)


update.mount(settings, when="configuring", takes_keys=True)
update.mount(side, when="beside", takes_keys=True)  # what is under the chat of a sub-agent only shows


@update.on(Saved)
def saved(m: Chat, _msg: Saved) -> Chat:
    return read_again(m.set(servers=known_servers()))


# ---------------------------------------------------------------- sending


def send_prompt(m: Chat):
    prompt = m.draft.value.strip()
    if not prompt:
        return m
    skill = skill_asked(m)
    if prompt.startswith("/") and not skill:
        return run_command(m)
    if m.loading:
        return m, fx.toast("this chat is still opening: enter again in a moment")
    if not m.ready:
        return need_model(m)  # and here
    if skill:
        prompt = " ".join(("/" + skill[0], *skill[1:])).strip()
    # the screen, the saved conversation and the model never get a key
    sent, whole = message(m.root, m.draft, prompt), m.draft.whole(prompt)
    full = sent.whole + sent.files
    if skill:
        try:
            full = called(skill[0], sent.whole.removeprefix("/" + skill[0]).strip()) + sent.files
        except (OSError, ValueError) as e:
            return m.add(Entry("error", f"could not read the skill {skill[0]}: {e}"))
    said = [fx.toast(KEY_HIDDEN, "warning")] if sent.whole != whole else []
    clean = cleaner()
    kept = m.draft.prompt(prompt, clean)
    m.outbox.add(sent.shown, full, tuple(sent.read), sent.received, used_pastes(m.draft, prompt, clean))
    m = synced(m).set(draft=m.draft.clear(), scroll=0, menu=0, hist_pos=-1, prompts=(*m.prompts, kept)[-MAX_PROMPTS:])
    if m.busy:  # it goes at the next step of the agent
        return m, [save_prompt(kept), *said]
    m.outbox.held = False
    m, answer = flush(m)  # after what was still waiting
    return m, [answer, save_prompt(kept), autosave(m), *said]


# ---------------------------------------------------------------- stream


@update.on((Delta, Thought, ToolCall, ToolResult, Changed, Drawn, Ask, Done, Failed, Compacted, TaskAssigned, TaskSaid,
            TaskEnded, NewTask, WhoIsOpen, Mailed, Traced, Planned,
            Shortened, GoalMet, LoopSaid, NewChat, ServerSeen, LookAtTerminal,
            ArchiveChat, RenameChat, LookAtTasks, Delivered, WhoWorks, WentOn, TreeMade))
def by_run(m: Chat, msg):
    """Each message goes to the conversation whose agent sent it; one from an answer already dropped goes nowhere."""
    if msg.run == m.run:
        now = time.monotonic()
        # None: goes on to the right handler
        return update(m.set(heard=now), msg) if now - m.heard >= HEARD_EVERY else None
    task = answering(m, msg.run)
    if task is not None:
        return follow_up(m, task, msg)
    there = next((t for t in m.others if t.run == msg.run or answering(t, msg.run)), None)
    if there is not None:
        return elsewhere(m, there, msg, update)
    if isinstance(msg, Ask):
        settle(msg)  # deny it, so the agent can finish
    if isinstance(msg, (WhoIsOpen, WhoWorks)) and not msg.future.done():
        msg.future.set_result(())
    if isinstance(msg, ANSWERED_NONE) and not msg.future.done():
        msg.future.set_result(None)
    if isinstance(msg, TreeMade) and not msg.problem:  # its chat closed meanwhile
        return m, leave(msg.root)
    return m


def answering(t: Talk, run: int) -> Task | None:
    """The sub-agent of this conversation that works alone in this run."""
    return next((task for task in t.turns_aside if task.run == run), None)


@update.on(Changed)
def on_changed(m: Chat, msg: Changed):
    """The file goes to the end of the list, with every change of this conversation in one diff."""
    before = next((e for e in m.edits if e.path == msg.path), Edit("", made=msg.made))
    diff = "\n".join(part for part in (before.diff, msg.diff) if part)
    edit = Edit(msg.path, diff, made=before.made)
    return agent_wrote(m.set(edits=(*(e for e in m.edits if e.path != msg.path), edit)), msg.path)


@update.on(Drawn)
def on_drawn(m: Chat, msg: Drawn) -> Chat:
    return m.set(entries=drawn(m.entries, msg))


@update.on(ServerSeen)
def on_server_seen(m: Chat, msg: ServerSeen) -> Chat:
    return m.set(seen=(*(s for s in m.seen if s[0] != msg.name), (msg.name, msg.error)))


@update.on(Planned)
def on_planned(m: Chat, msg: Planned) -> Chat:
    """The time of a step counts from when the agent went to it."""
    before, now = current_step(m.plan), current_step(msg.steps)
    return m.set(plan=msg.steps, step_at=m.step_at if before == now else time.monotonic())


@update.on((Delta, Thought, ToolCall))
def on_said(m: Chat, msg):
    m = m.set(entries=joined(m.entries, msg))
    return (m, autosave(m)) if m.shelved and isinstance(msg, ToolCall) else m  # the app can die in the call


@update.on(ToolResult)
def on_tool_result(m: Chat, msg: ToolResult) -> Chat:
    i, before, cmds = call_of(m.entries, msg), m.commands, []
    if i is not None:
        m = follow_command(m, m.entries[i], msg.content)
        cmds = [guard_command(c.root, c.id) for c in m.commands if c not in before]
    m = m.set(entries=joined(m.entries, msg))
    if m.shelved:
        cmds.append(autosave(m))
    return (m, cmds) if cmds else m


def turn_over(m: Chat, msg: Done | Failed):
    """What the turn took: its time and its cost."""
    before = m.cost
    m, paid = charge(m, m.model_name, msg.tokens, msg.apart)
    return m.set(last_cost=m.cost - before, worked=m.worked + time.monotonic() - m.started), paid


def signed(m: Chat) -> Chat:
    """The last answer says who wrote it, in how long and how fast."""
    i = next((i for i in range(len(m.entries) - 1, -1, -1) if m.entries[i].role in ("assistant", "user")), None)
    if i is None or m.entries[i].role == "user":
        return m
    tokens, seconds = m.wrote
    parts = [m.acting_mode, short_model(m.model_name), lasted(time.monotonic() - m.started)]
    if tokens and seconds:
        parts.append(f"{tokens / seconds:.0f} tok/s")
    return m.set(entries=set_at(m.entries, i, m.entries[i].set(foot=" · ".join(parts))))


@update.on(Done)
def on_done(m: Chat, msg: Done):
    i, o = msg.tokens[:2]
    m, paid = turn_over(m, msg)
    m = signed(m)
    m = m.set(busy=False, history=msg.history, tokens=(m.tokens[0] + i, m.tokens[1] + o), token=None,
              context=msg.context or m.context, **look(m.root))
    m = settle_agents(m)
    follows = after_turn(m)
    if isinstance(follows, tuple):  # the messages of other conversations wait until the goals end
        m, answer = follows
        return m, [answer, autosave(m), paid]
    m, upkeep = tend(after_run(follows or m))
    m, answer = flush(m)  # what you wrote goes before anything else
    if not m.busy:
        m, answer = wake(m)
    told = None
    # with a message to read or a background task, it is not over
    if m.owes and not (m.busy or m.mail.left() or m.jobs or m.reports):
        m, told = answer_for(m, m, "It ended its turn without writing to you.")
    return m, [answer, autosave(m), None if m.busy else look_at_mail(m.number, m.mail), upkeep, told, paid]


@update.on(Shortened)
def on_shortened(m: Chat, msg: Shortened) -> Chat:
    return m.add(Entry("info", f"old turns became a summary: about {msg.before:,} → {msg.after:,} tokens. All of it "
                               "stays here, and the assistant can search it"))


@update.on(WentOn)
def on_went_on(m: Chat, _msg: WentOn) -> Chat:
    return m.add(Entry("info", "it reached the requests of one stretch and goes on by itself"))


@update.on(Compacted)
def on_compacted(m: Chat, msg: Compacted):
    """The summary replaces the history sent to the model; the messages on screen stay."""
    i, o = msg.tokens[:2]
    before = m.context or i  # the request that wrote the summary carried the whole history
    m, paid = charge(m, msg.by or m.model_name, msg.tokens)
    m = m.set(busy=False, history=msg.history, context=o, tokens=(m.tokens[0] + i, m.tokens[1] + o))
    note = f"conversation compacted: {before:,} → about {o:,} tokens of context\n\n{msg.summary}"
    m, answer = flush(m.add(Entry("info", note)))
    if not m.busy:
        m, answer = wake(m)
    return m, [answer, autosave(m), None if m.busy else look_at_mail(m.number, m.mail), paid]


@update.on(Failed)
def on_failed(m: Chat, msg: Failed):
    """The failed turn stays in the history, so "what went wrong?" has an answer."""
    i, o = msg.tokens[:2]
    m.outbox.held = True
    m, paid = turn_over(m, msg)
    m = m.add(Entry("error", msg.error)).set(busy=False, token=None, over="", history=msg.history or m.history,
                                             failed=msg.error != STOPPED, tokens=(m.tokens[0] + i, m.tokens[1] + o),
                                             limited=msg.limit,
                                             **look(m.root))
    m = settle_agents(m)
    m = traced(m, Traced(msg.run, "error", "the turn ended", msg.error))
    looped = m.loop is not None
    m = run_stopped(goals_ended(m, "the turn failed"), "the turn failed")
    how = f"It did NOT finish, it {msg.error}." if msg.limit else f"It failed: {msg.error}"
    m, told = answer_for(m, m, "The user stopped it." if msg.error == STOPPED else how)
    return m, [autosave(m), look_at_mail(m.number, m.mail) if looped and m.loop is None else None, told, paid]


# ---------------------------------------------------------------- sub-agents, background commands, other chats

update.on(Delivered)(delivered)
update.on(Traced)(traced)
update.on(TaskAssigned)(assigned)
update.on(TaskSaid)(agent_said)
update.on(TaskEnded)(ended)
update.on(NewTask)(job_wanted)
update.every(LOOK_REPORTS, when="reporting")(bring_reports)
update.on(CommandSeen)(command_seen)
update.every(COMMAND_POLL, when="commands_running")(look_at_commands)
update.on(GoalMet)(goal_met)
update.on(LoopSaid)(loop_said)
update.every(LOOK, when="looping")(look_at_loops)
update.on(Reviewed)(reviewed)
update.on(Fetched)(fetched)
update.on(WhoIsOpen)(who_is_open)
update.on(NewChat)(chat_wanted)
update.on(LookAtTerminal)(look_at_terminal)
update.on(ShellReady)(shell_ready)
update.on(CommandOver)(command_over)
update.on(ArchiveChat)(archive_wanted)
update.on(RenameChat)(rename_wanted)
update.on(LookAtTasks)(look_at_tasks)
update.on(WhoWorks)(who_works)
update.on(Reported)(reported)
update.on(Mailed)(mailed)
update.on(MailWaiting)(mail_waiting)


# ---------------------------------------------------------------- agent requests (permission, question)


@update.on(Ask)
def on_ask(m: Chat, msg: Ask):
    aid, msg = m.ask_seq + 1, naming_chats(m, msg)
    return m.set(ask_seq=aid, asks=m.asks + ((aid, msg),)), request_dialog(m, aid, msg)


# ---------------------------------------------------------------- cmd replies


update.on(ModelsLoaded)(models_loaded)
update.on(ModelsFailed)(models_failed)
update.on(Unsaved)(unsaved)
update.on(HomeLoaded)(home_loaded)
update.on(OpenSeen)(open_seen)
update.on(OpenLoaded)(open_loaded)
update.every(RESUME_EVERY, when="resuming")(resume_next)
update.every(KEEP_EVERY, when="shelved")(keep_now)
update.on(Machine)(looked)
update.on(ServerStopped)(server_stopped)
update.every(LOOK_EVERY, when="machine_shown")(look_again)
update.on(Recording)(recording)
update.on(Heard)(heard)


@update.on(SessionLoaded)
def session_loaded(m: Chat, msg: SessionLoaded):
    """A saved conversation comes back in its project; one already open is only shown."""
    there = next((t for t in m.talks if t.session == msg.id), None)
    if there is not None:
        return open_chat(m, there.number)
    if m.shelf is not None and not m.shelf.claim(msg.id):
        return m.add(Entry("error", "this conversation is open in another window"))
    root = Path(msg.root) if msg.root and Path(msg.root).is_dir() else m.project
    tree = Path(str(msg.setup.get("tree", "")))
    root = tree if project_of(tree) == root and tree.is_dir() else root
    m = moved_to(m, root) if blank(m) else new_talk(m, root)
    note = Entry("info", f"conversation `{msg.id}` resumed ({len(msg.entries)} messages)")
    return m.set(**restored(m, msg)).add(note)


@update.on(SessionFailed)
def session_failed(m: Chat, msg: SessionFailed) -> Chat:
    return m.add(Entry("error", f"could not open the conversation: {msg.error}"))


update.on(TreeMade)(tree_made)
update.on(TreeKept)(tree_kept)
update.on(Archived)(archived)
update.on(NotSaved)(not_saved)
update.on(UsageLoaded)(usage_loaded)
update.on(UsedNow)(used)


@update.on(SetLook)
def theme_changed(m: Chat) -> Chat:
    return m


# ---------------------------------------------------------------- mouse (the icons and sections call their own)


@update.on(Click, target=("menu", int))
def click_menu(m: Chat, msg: Click):
    """Click a row of the / or @ dropdown: mark it and accept it, like enter."""
    items = menu_items(m)
    if not items:
        return m
    first = max(0, min(m.menu, len(items) - 1) - MENU_ROWS + 1)  # the dropdown shows a window of the list
    m = m.set(menu=min(first + msg.target[1], len(items) - 1))
    return complete(m) if items[0].file is not None else run_command(m)


update.key(TERMINAL_KEY)(cmd_terminal)  # the shell never gets this key: it comes here, and hides the pane


update.key(FILES_KEY)(cmd_files)
update.key(BOARD_KEY)(cmd_board)
update.key(FOCUS_KEY)(cmd_focus)
update.key(DEBUG_KEY)(cmd_debug)
update.key("e", when="file_marked")(edit_marked)  # before the explorer's own, which starts $EDITOR
update.on(OpenFile)(open_picked)
update.on(Closed)(after_close)
update.every(DISK_LOOK, when="bench_shown")(follow_disk)
update.mount(files_path, explorer_update, when="tree_shown")


@update.key("ctrl+r")
def toggle_latest_raw(m: Chat) -> Chat:
    """Show or hide the latest answer exactly as it was received (other messages: click the bullet)."""
    i = latest(m.entries, "assistant")
    return m if i is None else toggle_raw(m, i)


@update.on(Scroll, unless="covered")
def on_scroll(m: Chat, msg: Scroll) -> Chat:
    return m.set(scroll=max(0, m.scroll - msg.delta * 3))


# ---------------------------------------------------------------- keyboard


def cancel_run(m: Chat) -> Chat:
    m.outbox.held, m.outbox.interrupted = True, False
    m = goals_ended(m, "you stopped them")  # here: the turn may have just ended well, and the next would begin
    m = run_stopped(m, "you stopped it")
    if m.token is None:  # compacting: there is no stream to stop, so just drop the answer when it comes
        return new_run(m).set(busy=False).add(Entry("info", "stopped"))
    m.token.cancel()  # side effect on purpose: stops the stream in progress
    return m


update.key("ctrl+c", when="busy")(cancel_run)  # not busy: ctrl+c is the App's quit key (asks first)


@update.key("ctrl+o")
def toggle_latest_thinking(m: Chat) -> Chat:
    """Open/close only the latest thinking (the others: click the header)."""
    i = latest(m.entries, "thinking")
    return m if i is None else toggle_entry(m, i)


update.key("f2")(cmd_settings)
update.key("ctrl+p")(open_palette)  # instead of the App's own, which knows only the keys
update.key("ctrl+n")(cmd_new)
update.key("ctrl+g")(cmd_chats)
update.key("alt+a")(cmd_home)
update.key(SIDE_CHAT_KEY)(cmd_side)
update.key(SEND_KEY)(send_now)
update.key("alt+l")(cmd_look)
update.key(CONTINUE_KEY)(keep_going)
update.key("alt+up")(previous_chat)
update.key("alt+down")(next_chat)
update.key("alt+p")(cmd_project)
for section, row, key in ((PROVIDERS, "", "alt+c"), (VARIABLES, "", "alt+v"), (TOOLS, "new server", "alt+s"),
                          (RULES, "hooks this", "alt+h"), (RULES, "", "alt+i")):
    update.key(key)(partial(open_settings, section=section, row=row))
update.key("alt+n")(cmd_memory)
update.key("alt+e")(pick_file)
update.key("alt+r")(cmd_voice)
update.key("alt+m")(partial(run_option, name="model"))
update.key("alt+o")(show_pasted)
update.on(Click)(marker_clicked)  # in the field of the conversation or of the window over it


@update.on(Chosen)
def option_chosen(m: Chat, msg: Chosen):
    return update(m, Key(msg.key))


@update.key("f4")
def toggle_chats(m: Chat):
    return setting_changed(m, Change("chats", not m.prefs.chats))


@update.key("shift+tab")
def switch_mode(m: Chat):
    return None if menu_items(m) else next_mode(m)  # None: the open menu takes it (it moves up)


@update.key("ctrl+b")
def toggle_sidebar(m: Chat):
    return setting_changed(m, Change("sidebar", not m.prefs.sidebar))


@update.key("ctrl+l", when="idle")
def ctrl_l(m: Chat):
    return cmd_clear(m, "")


@update.key("esc", when="busy")
def esc(m: Chat):
    return None if menu_items(m) else cancel_run(m)  # None: the open menu takes it (it closes)


def browse(m: Chat, step: int) -> Chat:
    """↑/↓ on an empty field (or already browsing) walks through the previous prompts."""
    if not m.prompts:
        return m
    pos = (len(m.prompts) if m.hist_pos < 0 else m.hist_pos) + step
    if pos >= len(m.prompts):
        return m.set(hist_pos=-1, draft=m.draft.clear())
    return m.set(hist_pos=max(0, pos), draft=m.draft.recall(m.prompts[max(0, pos)]))


@update.on(Key)
def on_key(m: Chat, key: Key):
    items = menu_items(m)
    if items:
        handled = on_menu_key(m, key, items)
        if handled is not None:
            return handled
    match key.name:
        case "up" if not m.busy and (not m.draft.value or m.hist_pos >= 0):
            return browse(m, -1)
        case "down" if m.hist_pos >= 0:
            return browse(m, 1)
        case "enter":
            return send_prompt(m)
        case "pgup":
            return m.set(scroll=m.scroll + 10)
        case "pgdn":
            return m.set(scroll=max(0, m.scroll - 10))
    return None
