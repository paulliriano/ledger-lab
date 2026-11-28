#!/usr/bin/env python3
import os
import sys
from twilio.rest import Client

ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER")
TARGET_NUMBER = "+16787482947"

def dispatch_call(message: str) -> None:
    if not (ACCOUNT_SID and AUTH_TOKEN and TWILIO_NUMBER):
        print("[!] Twilio credentials not found in environment. Call skipped.")
        return

    client = Client(ACCOUNT_SID, AUTH_TOKEN)
    twiml = f"""
    <Response>
        <Pause length="1"/>
        <Say voice="Polly.Matthew-Neural" language="en-US">
            Hey Paul, this is Paul OS alert system. {message}
        </Say>
        <Pause length="1"/>
        <Say voice="Polly.Matthew-Neural" language="en-US">
            Check your dashboard immediately. Goodbye.
        </Say>
    </Response>
    """
    call = client.calls.create(twiml=twiml, to=TARGET_NUMBER, from_=TWILIO_NUMBER)
    print(f"[+] Call placed successfully. SID: {call.sid}")

if __name__ == "__main__":
    msg = sys.argv[1] if len(sys.argv) > 1 else "Urgent breaker alert. Check Ledger Lab."
    dispatch_call(msg)
