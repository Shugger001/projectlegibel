---
name: research-libraries
description: Use OpenBB and GS Quant only as optional research libraries inside Legibel.
---

If `openbb` or `gs_quant` is installed, use them for research summaries. Do not treat their output as licensed bid/ask, calendar completeness, or empirical acceptance. Do not call Alpaca order endpoints. Prefer `scripts/research_stack.py` and `GET /api/research/external-stack`.
