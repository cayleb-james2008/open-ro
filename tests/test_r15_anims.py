from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYFRAME_PLAYER = ROOT / "assets" / "r15_anims" / "KeyframeRigPlayer.luau"


def test_keyframe_rig_player_supports_r6_and_single_pass_fk() -> None:
    text = KEYFRAME_PLAYER.read_text(encoding="utf-8")
    for token in (
        "isR6",
        "r6Motors",
        "applyR6Retarget",
        "applyPoseMap",
        "fkOps",
        "rebuildFkOps",
        "_KeyframeSuppressed",
        "AnimationConstraint",
        "animConstraintsByPart",
        "getJointCounts",
    ):
        assert token in text, f"KeyframeRigPlayer missing {token}"

    assert text.count("for _pass = 1, 6") == 0, "Multi-pass per-frame FK should not remain in KeyframeRigPlayer"
