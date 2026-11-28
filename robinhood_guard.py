#!/usr/bin/env python3
import json
import sys
import time
from pathlib import Path

FORBIDDEN_TOOLS = {
    "place_option_order", "place_crypto_order", "initiate_transfer",
    "withdraw_funds", "enable_margin"
}

def deny(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": f"[ROBINHOOD GUARD BLOCKED] {reason}"}))
    sys.exit(0)

def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        deny("Could not parse payload. Failing closed.")

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})

    for bad in FORBIDDEN_TOOLS:
        if bad in tool_name:
            deny(f"Tool {tool_name} is permanently restricted by risk policy.")

    if "place_equity_order" not in tool_name:
        print(json.dumps({"decision": "allow"}))
        sys.exit(0)

    # Check live control
    ctrl_file = Path("lab_control/control")
    if not ctrl_file.exists():
        deny("lab_control/control missing.")
    try:
        ctrl = json.loads(ctrl_file.read_text())
        if ctrl.get("kill_switch") is True or ctrl.get("paused") is True:
            deny("Kill switch or pause is active.")
    except Exception:
        deny("Corrupt control file.")

    # Check live ticket
    ticket_file = Path("lab_control/last_live_check.json")
    if not ticket_file.exists():
        deny("No live-check ticket found. Run `python3 main.py` first.")

    try:
        ticket = json.loads(ticket_file.read_text())
    except Exception:
        deny("Corrupt ticket file.")

    if ticket.get("status") != "CLEARED":
        deny(f"Ticket status is {ticket.get('status')}, expected CLEARED.")

    if time.time() - float(ticket.get("timestamp", 0)) > 900:
        deny("Ticket expired (> 15 minutes old). Re-run `python3 main.py`.")

    symbol = tool_input.get("symbol")
    side = tool_input.get("side", "").lower()
    qty = float(tool_input.get("quantity", 0))
    limit_price = float(tool_input.get("limit_price", 0))
    ref_price = float(ticket.get("reference_price", 0))

    if symbol != ticket.get("symbol") or side != ticket.get("side", "").lower():
        deny(f"Order ({side} {symbol}) does not match cleared ticket.")

    if qty != 1.0:
        deny(f"Whole share enforcement requires quantity == 1, got {qty}.")

    if side == "buy":
        if limit_price <= 0:
            deny("Limit price must be greater than zero.")
        collar = abs(limit_price - ref_price) / ref_price
        if collar > 0.03:
            deny(f"Limit price ${limit_price:.2f} is outside the 3% collar of ${ref_price:.2f}.")

    print(json.dumps({"decision": "allow"}))

if __name__ == "__main__":
    main()
