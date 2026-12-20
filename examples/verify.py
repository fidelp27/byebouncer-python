"""Single-email verification example.
Run: BB_API_KEY=bb_live_... python examples/verify.py"""

import os

from byebouncer import ByeBouncer

with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    result = client.verify("user@gmail.com")
    print(f"{result.email} → {result.status} ({result.action})")
    print(f"Signals: {', '.join(result.signals)}")
    print(f"Credits left: {result.credits_remaining}")
