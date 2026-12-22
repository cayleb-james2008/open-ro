"""`./ro schedule`: come back every day without being asked.

Best is the agent app's own scheduler, because the person sees the result in the chat. When the app has none, this
computer's scheduler starts the agent's command-line program with the same request.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from . import store

NAME = "open-ro-daily"
LONGEST = 2 * 60 * 60  # seconds a round may take

# Windows would skip a laptop that is asleep or not plugged in. This makes up for a missed time and does not mind batteries.
WINDOWS = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Open-Ro looks after the game once a day. Turn it off with: ro schedule --off</Description></RegistrationInfo>
  <Triggers><CalendarTrigger>
    <StartBoundary>2026-01-01T{at}:00</StartBoundary>
    <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
  </CalendarTrigger></Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT3H</ExecutionTimeLimit>
  </Settings>
  <Actions><Exec><Command>{program}</Command><Arguments>{words}</Arguments></Exec></Actions>
</Task>
"""

ASK = ("You look after this person's Roblox game. Read AGENTS.md in this folder, then run ./ro today and do everything "
       "it lists for you, most important first, inside the limits it shows. Nobody is there to answer you now, so never "
       "wait for a reply: the one thing you need from the person goes into the note. Finish with ./ro today --note.")

# Each gets the least it needs to edit the game and run ./ro without a person there to press "allow".
AGENTS = {
    "claude": ["-p", ASK, "--permission-mode", "acceptEdits",
               "--allowedTools", "Bash(./ro *),PowerShell(./ro *),Read,Edit,Write,Glob,Grep"],
    "codex": ["exec", "--skip-git-repo-check", "--approve-for-me", "--add-dir", "{private}", ASK],
    "opencode": ["run", ASK],
    "copilot": ["-p", ASK, "--no-ask-user", "--allow-tool=shell(./ro:*), write"],
}


def found_agents() -> list[str]:
    return [name for name in AGENTS if shutil.which(name)]


def _command() -> list[str]:
    """What the computer's scheduler starts. On Windows without a black window popping up."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return [str(quiet if quiet.is_file() else sys.executable), str(store.ROOT / "openro"), "schedule", "--run"]


def _call(*words: str, may_fail: bool = False) -> None:
    done = subprocess.run(words, capture_output=True, text=True, errors="replace", timeout=60, check=False)
    if done.returncode and not may_fail:
        raise store.Stop(f"This computer's scheduler said no: {(done.stderr or done.stdout).strip()[-400:]}")


def _mac_file() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{NAME}.plist"


def _linux_files() -> tuple[Path, Path]:
    home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"
    return home / f"{NAME}.service", home / f"{NAME}.timer"


def turn_on(at: str) -> None:
    command, path = _command(), os.environ.get("PATH", "")
    if os.name == "nt":
        with tempfile.TemporaryDirectory() as folder:
            task = Path(folder) / "task.xml"
            task.write_text(WINDOWS.format(at=at, program=escape(command[0]), words=escape(subprocess.list2cmdline(command[1:]))),
                            encoding="utf-16")
            _call("schtasks", "/Create", "/F", "/TN", NAME, "/XML", str(task))
    elif sys.platform == "darwin":
        hour, minute = map(int, at.split(":"))
        _mac_file().parent.mkdir(parents=True, exist_ok=True)
        _mac_file().write_bytes(plistlib.dumps({
            "Label": NAME, "ProgramArguments": command, "EnvironmentVariables": {"PATH": path},
            "StartCalendarInterval": {"Hour": hour, "Minute": minute}}))
        _call("launchctl", "bootout", f"gui/{os.getuid()}/{NAME}", may_fail=True)
        _call("launchctl", "bootstrap", f"gui/{os.getuid()}", str(_mac_file()))
    else:
        if not shutil.which("systemctl"):
            raise store.Stop("This Linux has no systemd, so it cannot be set up from here. Add this to cron yourself: "
                             + " ".join(command))
        service, timer = _linux_files()
        quoted = " ".join('"' + word.replace("%", "%%") + '"' for word in command)
        store.write_text(service, f"[Unit]\nDescription=Open-Ro daily round\n[Service]\nType=oneshot\n"
                                  f'Environment="PATH={path.replace("%", "%%")}"\nExecStart={quoted}\n')
        store.write_text(timer, f"[Unit]\nDescription=Open-Ro daily round\n[Timer]\nOnCalendar=*-*-* {at}:00\n"
                                "Persistent=true\n[Install]\nWantedBy=timers.target\n")
        _call("systemctl", "--user", "daemon-reload")
        _call("systemctl", "--user", "enable", "--now", timer.name)


def turn_off() -> None:
    if os.name == "nt":
        _call("schtasks", "/Delete", "/F", "/TN", NAME, may_fail=True)
    elif sys.platform == "darwin":
        _call("launchctl", "bootout", f"gui/{os.getuid()}/{NAME}", may_fail=True)
        _mac_file().unlink(missing_ok=True)
    elif shutil.which("systemctl"):
        _call("systemctl", "--user", "disable", "--now", f"{NAME}.timer", may_fail=True)
        for path in _linux_files():
            path.unlink(missing_ok=True)


def one_round() -> int:
    """Started by the scheduler. Writes what the agent said to my-games/daily.log."""
    daily = store.person().get("daily") or {}
    program = shutil.which(daily.get("with") or "")
    log = store.games_home() / "daily.log"
    before = log.read_text(encoding="utf-8", errors="replace")[-200_000:] if log.is_file() else ""
    if not program:
        store.write_text(log, f"{before}\n== {store.now()}\nThe agent {daily.get('with')} is not on this computer any more.\n")
        return 1
    words = [word.replace("{private}", str(store.private_home())) for word in AGENTS[daily["with"]]]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    with store.only_one("daily", wait=1, stale=LONGEST + 600):
        try:
            done = subprocess.run([program, *words], cwd=store.ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=LONGEST, check=False, **flags)
            said, code = done.stdout + done.stderr[-2000:], done.returncode
        except subprocess.TimeoutExpired:
            said, code = "It took longer than two hours and was stopped.", 1
    store.write_text(log, f"{before}\n== {store.now()} (exit {code})\n{said}\n")
    return code


def add_args(parser) -> None:
    parser.add_argument("--at", default="17:00", metavar="HH:MM", help="what time of day")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--with", dest="agent", choices=list(AGENTS), help="let this computer start that agent every day")
    how.add_argument("--app", action="store_true", help="you made the daily task in your own app; just remember that")
    how.add_argument("--off", action="store_true", help="stop coming back")
    how.add_argument("--run", action="store_true", help="do one round now; the scheduler uses this")


def run(args) -> int:
    from .me import clock
    at, person = clock(args.at), store.person()
    if args.run:
        return one_round()
    if args.off:
        turn_off()
        person.pop("daily", None)
        store.save_person(person)
        print("The daily round is off. If you also made a task in your app, remove it there.")
        return 0
    if args.app or args.agent:
        if args.agent and args.agent not in found_agents():
            raise store.Stop(f"{args.agent} is not a command on this computer. Found: {', '.join(found_agents()) or 'none'}.")
        if args.agent:
            turn_on(at)
        else:
            turn_off()  # never two rounds a day
        store.save_person({**person, "daily": {"at": at, "with": args.agent or "app"}})
        print(f"Set: every day at {at}. The computer has to be on" + ("." if args.agent else " and your app open."))
        return 0
    print(f"""ASK THE PERSON FIRST: "Shall I look after the game every day at {at}, also when you are not here?"

BEST, when your app can schedule tasks (Claude desktop, ChatGPT, OpenCode, Antigravity): make a daily task
there, in this folder ({store.ROOT}), with exactly these words, then run: ./ro schedule --at {at} --app

  {ASK}
""")
    here = found_agents()
    print("OTHERWISE this computer can start you: " + (" or ".join(f"./ro schedule --at {at} --with {name}" for name in here)
                                                        or "not possible, no agent command was found on this computer."))
    return 0
