from decimal import Decimal as D

from services.demo_integration.journal import read_journal
from services.demo_integration.quality import measure_against_submission
from services.mt5_bridge.inventory import DealEvidence
from tests.market_helpers import NOW


def test_journal_binds_completed_position(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_text(
        "\n".join(
            [
                '{"event":"preflight","server":"TEST","symbol":"EURUSDm","execute":true}',
                '{"event":"submission_started","leg":"open","request":{"symbol":"EURUSDm","volume":0.01,"type":0,"price":1.09972}}',
                '{"event":"submission_returned","leg":"open","retcode":10009,"order_id":1,"deal_id":11}',
                '{"event":"opening_fill","position_id":7,"deal_id":11}',
                '{"event":"submission_started","leg":"close","request":{"symbol":"EURUSDm","volume":0.01,"type":1,"price":1.09962}}',
                '{"event":"submission_returned","leg":"close","retcode":10009,"order_id":2,"deal_id":12}',
                '{"event":"closing_fill","position_id":7,"deal_id":12}',
                '{"event":"completed","position_id":7}',
            ]
        )
        + "\n"
    )
    journal = read_journal(path)
    assert journal.completed is True
    assert journal.position_ids == (7,)
    assert journal.submissions[0].intended_price == D("1.09972")
    assert journal.submissions[1].deal_id == 12


def test_submission_slippage_is_not_a_quote():
    deal = DealEvidence.model_validate(
        {
            "ticket": 11,
            "order_id": 1,
            "position_id": 7,
            "symbol": "EURUSDm",
            "type_code": 0,
            "entry_code": 0,
            "volume": "0.01",
            "price": "1.09970",
            "profit": "0.0",
            "commission": "0.0",
            "swap": "0.0",
            "fee": "0.0",
            "occurred_at": NOW,
        }
    )
    result = measure_against_submission(deal, D("1.09972"), tick_size=D("0.00001"))
    assert result["status"] == "MEASURED_AGAINST_SUBMISSION"
    assert result["slippage"] == "-0.00002"
    assert result["execution_eligible"] is False
