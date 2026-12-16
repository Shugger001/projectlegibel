from services.market_data.conditional_replays import public_replays


def test_public_replays_omit_sessions_and_cannot_unlock(tmp_path):
    empty = public_replays(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_REPLAY"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026-m5-conditional-replay.json").write_text(
        '{"status":"CONDITIONAL_TECHNICAL_REPLAY","symbol":"EURUSD",'
        '"executed_orders":0,"financial_performance":null,'
        '"counts":{"CANDIDATE":2},"sessions":[{"decisions":[{"net_pnl_usd":"-1"}]}]}'
    )
    report = public_replays(folder)
    assert report["status"] == "CONDITIONAL_TECHNICAL_REPLAY_NOT_ACCEPTED"
    assert report["files"][0]["executed_orders"] == 0
    assert report["files"][0]["candidate_count"] == 2
    assert all("sessions" not in item for item in report["files"])
    assert report["live_unlocked"] is False
    (folder / "bad-conditional-replay.json").write_text(
        '{"status":"CONDITIONAL_TECHNICAL_REPLAY","symbol":"EURUSD",'
        '"executed_orders":4,"financial_performance":null,'
        '"counts":{"CANDIDATE":0},"sessions":[]}'
    )
    blocked = public_replays(folder)
    assert blocked["status"] == "REPLAY_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
