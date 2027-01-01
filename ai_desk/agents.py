"""Five transparent rule-based agent stubs; no autonomous live execution."""
from __future__ import annotations

AGENTS = [
    {"id": "scanner", "name": "Scanner", "role": "Validates that a symbol and side are present"},
    {"id": "risk_check", "name": "Risk Check", "role": "Rejects signals without explicit approval"},
    {"id": "sizer", "name": "Sizer", "role": "Calculates a 5% maximum paper risk budget"},
    {"id": "executor", "name": "Executor", "role": "Writes to the paper ledger only; no broker integration"},
    {"id": "logger", "name": "Logger", "role": "Records timestamped decisions"},
]

def status() -> list[dict[str, str]]:
    return [{**agent, "status": "READY"} for agent in AGENTS]
