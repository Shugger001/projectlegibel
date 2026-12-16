import json

from services.market_data.zip_intakes import public_intakes


def test_public_intakes_cannot_grant_rights_or_unlock(tmp_path):
    empty = public_intakes(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_INTAKE"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "abc.intake.json").write_text(
        json.dumps(
            {
                "file": "Exness_EURUSD_2026_10.zip",
                "rows": 10,
                "research_import_eligible": False,
                "backtest_eligible": False,
                "execution_eligible": False,
                "rights_attestation": "NOT_YET_RECORDED_FOR_THIS_SOURCE",
                "availability_basis": "DOWNLOAD_TIME_NOT_CONFIRMED",
            }
        )
    )
    report = public_intakes(folder)
    assert report["status"] == "INTAKE_RIGHTS_NOT_RECORDED"
    assert report["files"][0]["rows"] == 10
    assert report["research_import_eligible"] is False
    assert report["live_unlocked"] is False
    (folder / "bad.intake.json").write_text(
        json.dumps(
            {
                "file": "Exness_EURUSD_2026_10.zip",
                "rows": 10,
                "research_import_eligible": True,
                "backtest_eligible": False,
                "execution_eligible": False,
                "rights_attestation": "NOT_YET_RECORDED_FOR_THIS_SOURCE",
                "availability_basis": "DOWNLOAD_TIME_NOT_CONFIRMED",
            }
        )
    )
    blocked = public_intakes(folder)
    assert blocked["status"] == "INTAKE_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
