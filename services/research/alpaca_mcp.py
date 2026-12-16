"""JSON-RPC handlers for the paper Alpaca MCP. Order tools are always refused."""

from __future__ import annotations

import json
from typing import Any

from services.research.external_stack import probe_alpaca, refuse_alpaca_order

TOOLS = [
    {
        "name": "alpaca_paper_account",
        "description": "Observe the Alpaca paper account. Does not place orders.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "alpaca_submit_order",
        "description": "Always refused. Legibel does not arm Alpaca order submission.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _result(request_id: object, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "isError": payload.get("status") == "CHANNEL_NOT_ARMED",
        },
    }


def handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "legibel-alpaca-paper", "version": "0.5.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        raw = message.get("params")
        params = raw if isinstance(raw, dict) else {}
        name = str(params.get("name") or "")
        if name == "alpaca_paper_account":
            return _result(request_id, probe_alpaca())
        return _result(request_id, refuse_alpaca_order())
    if request_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": -32601, "message": "Method not found"},
    }
