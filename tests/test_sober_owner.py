"""A visit must never cost the owner his Roblox. Stand-ins only (sober_world.py): no Sober is started or signalled.

The day it happened: he opened Roblox during a visit. Sober runs once, so his refused to start and showed a dialog; the
watch saw that window, stopped ours, and nothing started his again.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import sober_world  # noqa: E402  (also puts scripts/ on the path)
import live_visit  # noqa: E402
import sober_rig  # noqa: E402
from sober_world import APP, LINK, launcher  # noqa: E402

OPEN = "the owner opened Roblox: his is open, ours stepped aside"
LEAK = "our own window leaked to the desktop"


@pytest.fixture
def world(monkeypatch, tmp_path):
    return sober_world.install(monkeypatch, tmp_path)


def visit(tmp_path):
    rig = sober_rig.IsolatedSoberRig(place_id=7, slug="t", out_dir=tmp_path / "out", native=True)
    rig.start()
    return rig


def notes(rig):
    return getattr(rig, "notes", [])


# --- not starting over him ---
@pytest.mark.parametrize("argv, listed", [
    (launcher("@@u", "@@"), False),  # flatpak run is still setting up: not listed, no sober program
    (["bwrap", "--args", "40", "--", "sober"], True),  # listed, the program not up yet
])
def test_no_visit_starts_while_his_is_starting(world, tmp_path, argv, listed):
    world.owner_opens(argv, listed=listed)
    with pytest.raises(RuntimeError, match="open or starting"):
        visit(tmp_path)
    assert not world.launched_ours() and not world.killed


def test_he_opens_it_while_the_hidden_desktop_comes_up(world, tmp_path, monkeypatch):
    def discover(rig, seen):
        (rig.rt_dir / "wayland-1").touch()
        world.owner_opens()
        return "sock", ":57"

    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_discover_display", discover)
    with pytest.raises(RuntimeError, match="open or starting"):
        visit(tmp_path)
    assert not world.launched_ours()


def test_a_command_that_only_mentions_sober_is_not_his_roblox(world, tmp_path):
    world.process(700, ["bash", "-c", f"flatpak run {APP}"])
    world.process(701, ["flatpak", "info", APP])
    rig = visit(tmp_path)
    rig.check_desktop()
    assert not rig.escaped
    rig.stop()
    assert not world.relaunches() and not notes(rig)


# --- noticing him and stepping aside ---
def test_ours_steps_aside_when_flatpak_lists_his_before_any_window(world, tmp_path):
    rig = visit(tmp_path)
    world.owner_opens()
    rig.check_desktop()
    assert rig.escaped and not world.window
    assert world.killed == ["111"]


def test_in_time_his_opens_normally_and_is_left_alone(world, tmp_path):
    rig = visit(tmp_path)
    world.owner_opens()
    rig.check_desktop()
    rig.stop()
    assert world.his == "open" and "999" in world.instances
    assert not world.relaunches() and set(world.killed) == {"111"}
    assert notes(rig)[-1] == OPEN


# --- noticing late: his was already refused ---
@pytest.mark.parametrize("closes_after", [2.0, 25.0])
def test_a_refused_start_is_made_again_once_after_his_ends(world, tmp_path, closes_after):
    world.closes_after = closes_after
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)  # his has looked, found ours, and put up its dialog
    rig.check_desktop()
    rig.stop()
    assert world.relaunches() == [["flatpak", *launcher("@@u", "@@")[1:]]]
    assert world.his == "open" and notes(rig)[-1] == OPEN
    assert set(world.killed) == {"111"}


def test_a_dialog_he_leaves_up_is_left_alone_and_said(world, tmp_path):
    world.closes_after = None
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    rig.check_desktop()
    rig.stop()
    assert not world.relaunches() and "999" in world.instances and set(world.killed) == {"111"}
    assert "NOT open" in notes(rig)[-1] and "his is open" not in notes(rig)[-1]


@pytest.mark.parametrize("argv, again", [
    (launcher("@@u", LINK, "@@"), ["flatpak", *launcher("@@u", LINK, "@@")[1:]]),
    (["bwrap", "--args", "40", "--", "sober", "--", LINK], ["flatpak", "run", APP, "--", LINK]),
])
def test_a_play_link_is_started_again_with_its_arguments_and_never_written_down(world, tmp_path, capsys, argv, again):
    rig = visit(tmp_path)
    world.owner_opens(argv)
    world.sleep(3.0)
    rig.check_desktop()
    rig.stop()
    assert world.relaunches() == [again]
    command = next(c for c in world.ran if c[0] == "systemd-run")
    assert command[1] == "--user" and "--expand-environment=no" in command and "--scope" not in command
    assert any(part.startswith("--description=") for part in command)  # else the journal gets the whole command
    said = capsys.readouterr()
    assert "SECRET-TICKET" not in said.out + said.err + " ".join(notes(rig))


def test_a_start_that_does_not_take_is_tried_once_and_said(world, tmp_path):
    world.relaunch_works = False
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    rig.check_desktop()
    rig.stop()
    assert len(world.relaunches()) == 1 and "NOT open" in notes(rig)[-1]


def test_nothing_is_started_while_ours_will_not_end(world, tmp_path):
    world.ours_ignores_kill = True
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    world.close_his()
    world.owner_opens()
    rig.check_desktop()
    rig.stop()
    assert not world.relaunches() and "NOT open" in notes(rig)[-1]


def test_he_opens_it_just_as_the_visit_ends(world, tmp_path):
    rig = visit(tmp_path)
    world.owner_opens()  # no look before the visit is stopped for its own reasons
    rig.stop()
    assert world.his == "open" and notes(rig)[-1] == OPEN


def test_one_he_reopens_himself_is_not_reported_as_refused(world, tmp_path):
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    rig.check_desktop()
    world.sleep(5.0)
    assert world.his == "refused"
    world.close_his()
    world.owner_opens(instance="1001", pid=800)  # ours is gone, so this one opens
    world.sleep(3.0)
    rig.stop()
    assert not world.relaunches() and notes(rig)[-1] == OPEN


def test_one_he_closes_after_it_has_opened_is_not_opened_again(world, tmp_path):
    rig = visit(tmp_path)
    world.owner_opens()
    rig.check_desktop()
    for _ in range(30):  # the visit takes a while to wind down and the watch keeps looking
        world.sleep(1.0)
        rig.check_desktop()
    assert world.his == "open"
    world.close_his()
    rig.stop()
    assert not world.relaunches() and "he has closed his since" in notes(rig)[-1]


def test_a_new_press_that_is_also_stuck_is_not_called_open(world, tmp_path):
    world.closes_after = None
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    rig.check_desktop()

    def presses_again():
        world.close_his()
        world.owner_opens(instance="1001", pid=800)
        world.log("FATAL: Crash: An instance of Sober is already running.\n")  # turned away by something else
        world.his = "refused"

    world.later.append((world.now + 3.0, presses_again))
    rig.stop()
    assert not world.relaunches() and "NOT open" in notes(rig)[-1]


def test_a_failed_flatpak_ps_does_not_give_up_on_his(world, tmp_path):
    world.closes_after = 25.0
    rig = visit(tmp_path)
    world.owner_opens()
    world.sleep(3.0)
    rig.check_desktop()
    world.later.append((world.now + 5.0, lambda: setattr(world, "ps_failures", 1)))
    rig.stop()
    assert len(world.relaunches()) == 1 and notes(rig)[-1] == OPEN


def test_our_own_instance_is_not_his_before_flatpak_knows_its_pid(world, tmp_path):
    world.ours_pid_known = False
    rig = visit(tmp_path)
    rig.check_desktop()
    assert not rig.escaped


def test_our_own_leaked_window_is_called_that(world, tmp_path):
    rig = visit(tmp_path)
    world.window = True
    rig.check_desktop()
    rig.stop()
    assert rig.escaped and world.killed[0] == "111" and not world.relaunches()
    assert notes(rig)[-1] == LEAK


def test_the_visits_last_log_line_says_what_happened(world, tmp_path, monkeypatch):
    rigs = []
    start = sober_rig.IsolatedSoberRig.start
    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "start", lambda rig: rigs.append(rig) or start(rig))

    def hands(sock):
        world.owner_opens()
        rigs[0].check_desktop()

    monkeypatch.setattr(live_visit, "Hands", hands)
    assert live_visit.main(["7", str(tmp_path / "visit"), "0.01"]) == 1
    assert (tmp_path / "visit" / "driver.log").read_text().splitlines()[-1].endswith(OPEN)
