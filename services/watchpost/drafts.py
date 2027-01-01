"""What a first draft is, the steps it may suggest, and the fixed text for each rule. Needs no model and no network."""

from pydantic import BaseModel

STEPS = {
    "call_person": "Call the person on a known number, and ask whether it was them",
    "end_sessions": "End all their sessions and reset the password",
    "check_sign_ins": "Look at everything this account did after the first suspicious sign-in",
    "block_address": "Block the address at the edge",
    "check_other_accounts": "Check whether any account signed in from the same address",
    "check_ticket": "Find the approved request for this change",
    "remove_role": "Remove the new role until someone has approved it",
    "isolate_till": "Take the till off the network, and keep it switched on for evidence",
    "check_destination": "Find out who owns the destination, and whether other tills reached it",
}


class Draft(BaseModel):
    summary: str
    suggestion: str
    reasons: list[dict]  # each has text and event_id
    steps: list[str]
    written_by: str


FIXED = {
    "guessed_password": ("Someone tried many passwords on one account in a short time.",
                         ["call_person", "end_sessions", "check_sign_ins"]),
    "password_spray": ("One address tried to sign in to many accounts, as people do with a common password.",
                       ["check_other_accounts", "block_address"]),
    "impossible_travel": ("One account signed in from two places that are too far apart for the time between. "
                          "A company network or phone provider can also cause this.",
                          ["call_person", "check_sign_ins"]),
    "new_admin": ("An account was given admin rights.", ["check_ticket", "remove_role"]),
    "till_talks_to_stranger": ("A till sent data to an address that tills don't normally use.",
                               ["isolate_till", "check_destination"]),
}  # fmt: skip


def fixed(alert: dict, events: list[dict]) -> Draft:
    summary, steps = FIXED[alert["rule"]]
    reasons = [{"text": alert["title"], "event_id": events[-1]["id"]}] if events else []
    return Draft(summary=summary, suggestion="unsure", reasons=reasons, steps=steps, written_by="fixed text")
