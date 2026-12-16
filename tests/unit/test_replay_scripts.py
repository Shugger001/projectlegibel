from services.market_data.replay_scripts import public_scripts


def test_public_scripts_are_not_executed_and_cannot_unlock(tmp_path):
    empty = public_scripts(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_SCRIPT"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "november-2026-week2-replay.py").write_text(
        'protocol_path = root / "november-2026-week2-m5-holdout-protocol.json"\n'
    )
    report = public_scripts(folder)
    assert report["status"] == "SOURCE_SCRIPT_NOT_EXECUTED"
    assert report["files"][0]["byte_count"] > 0
    assert "source" not in report["files"][0]
    assert report["live_unlocked"] is False
    (folder / "bad-replay.py").write_text("empirical_acceptance = True\nholdout-protocol.json\n")
    blocked = public_scripts(folder)
    assert blocked["status"] == "SCRIPT_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
