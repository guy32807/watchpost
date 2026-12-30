"""Uses the running system as a person would: starts practice attacks, waits for the alerts, claims one and closes it.

python scripts/smoke.py [http://localhost:3700]        needs only Python
"""

import json
import sys
import time
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3700"
browser = build_opener(HTTPCookieProcessor(CookieJar()))


def call(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(f"{BASE}/api{path}", data, {"Content-Type": "application/json"}, method=method)
    with browser.open(request, timeout=30) as answer:
        return json.load(answer)


call("POST", "/session", {"email": "ana@northlane.test", "password": "practice-only"})
newest = max((a["id"] for a in call("GET", "/alerts")["items"]), default=0)
attacks = call("GET", "/me")["practice"]
start = time.monotonic()
for attack in attacks:
    call("POST", f"/practice/{attack}")

while True:
    fresh = [a for a in call("GET", "/alerts")["items"] if a["id"] > newest]
    details = [call("GET", f"/alerts/{a['id']}") for a in fresh]
    if len(details) >= len(attacks) and all(d["draft"] for d in details):
        break
    if time.monotonic() - start > 60:
        sys.exit(f"After a minute there are {len(details)} of {len(attacks)} alerts: {[d['title'] for d in details]}")
    time.sleep(0.5)
print(f"{len(details)} attacks became alerts with drafts in {time.monotonic() - start:.1f} s")

alert = call("POST", f"/alerts/{details[0]['id']}/claim", {"version": details[0]["version"]})
closed = {"version": alert["version"], "verdict": "mistake", "note": "Smoke test."}
assert call("POST", f"/alerts/{alert['id']}/close", closed)["status"] == "closed"
print("Claimed one and closed it")
