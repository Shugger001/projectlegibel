import os
from pathlib import Path

from services.research.alpaca_mcp import handle
from services.research.external_stack import (
    probe_agent_skills,
    probe_all,
    probe_alpaca,
    refuse_alpaca_order,
)

ROOT = Path(__file__).resolve().parents[2]


def test_agent_skills_are_present_and_cannot_trade():
    report = probe_agent_skills(ROOT / "configs/agent_skills")
    assert report["status"] == "SKILLS_PRESENT"
    assert report["local_skill_count"] == 2
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False


def test_alpaca_live_env_is_refused(monkeypatch):
    monkeypatch.setenv("ALPACA_PAPER_TRADE", "false")
    monkeypatch.setenv("ALPACA_API_KEY", "paper-key")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "paper-secret")
    report = probe_alpaca(fetch=False)
    assert report["status"] == "LIVE_REFUSED"
    assert report["orders"] == "REFUSED"
    assert report["execution_eligible"] is False


def test_alpaca_order_tool_is_always_refused():
    refused = refuse_alpaca_order()
    assert refused["status"] == "CHANNEL_NOT_ARMED"
    assert refused["orders"] == "REFUSED"
    reply = handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "alpaca_submit_order"},
        }
    )
    assert reply is not None
    assert reply["result"]["isError"] is True


def test_stack_probe_never_unlocks():
    os.environ.pop("ALPACA_API_KEY", None)
    os.environ.pop("ALPACA_SECRET_KEY", None)
    os.environ.pop("ALPACA_PAPER_TRADE", None)
    report = probe_all(fetch_alpaca=False, skills=ROOT / "configs/agent_skills")
    assert report["status"] == "EXTERNAL_STACK"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["libraries"]["alpaca"]["orders"] == "REFUSED"
