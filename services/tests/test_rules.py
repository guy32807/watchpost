"""The rules need no database: `recent` is a list."""

from watchpost import practice, rules
from watchpost.events import parse


def findings(events: list[dict]) -> list[rules.Finding]:
    """Feeds the events in one at a time, as the detector does."""
    past, found = [], []

    def recent(match, until, window):
        same = [e for e in past if all(e.get(k) == v for k, v in match.items())]
        return [e for e in same if until - window < e["at"] <= until]

    for raw in events:
        event = parse.validate_python(raw)
        past.append(event.model_dump(mode="json") | {"at": event.at})
        found += rules.check(event, recent)
    return found


def test_guessing_is_worse_when_it_works():
    found = findings(practice.guessed_password())
    assert [f.severity for f in found] == [rules.MEDIUM] * 5 + [rules.HIGH]
    assert "after 12 failed" in found[-1].title


def test_a_few_typing_mistakes_are_fine():
    tries = [practice.sign_in("bea@x.test", False, "198.51.100.4", "Denver", 60 - i) for i in range(7)]
    assert findings([*tries, practice.sign_in("bea@x.test", True, "198.51.100.4", "Denver")]) == []


def test_old_failures_are_forgotten():
    old = [practice.sign_in("bea@x.test", False, "198.51.100.4", "Denver", 1200 + i) for i in range(20)]
    late = findings([*old, practice.sign_in("bea@x.test", True, "198.51.100.4", "Denver")])
    assert all(f.severity < rules.HIGH for f in late)


def test_a_spray_is_seen_although_no_account_looks_bad():
    found = findings(practice.password_spray())
    assert {f.rule for f in found} == {"password_spray"}
    assert found[0].subject.startswith("203.0.113.")


def test_travel_faster_than_an_airliner():
    assert [f.rule for f in findings(practice.impossible_travel())] == ["impossible_travel"]


def test_real_travel_is_fine():
    a = practice.sign_in("bea@x.test", True, "198.51.100.4", "Orlando", 4 * 3600)
    b = practice.sign_in("bea@x.test", True, "198.51.100.5", "Chicago")
    assert findings([a, b]) == []


def test_distance():
    # Minneapolis to Orlando is about 2,100 km
    assert 2050 < rules.distance_km(44.98, -93.27, 28.54, -81.38) < 2150


def test_making_yourself_admin_is_critical():
    assert findings(practice.new_admin())[0].severity == rules.CRITICAL
    by_other = practice.event("role_change", actor="ana@x.test", user="bea@x.test", role="admin")
    assert findings([by_other])[0].severity == rules.MEDIUM
    assert findings([by_other | {"role": "viewer"}]) == []


def test_tills_may_only_reach_known_places():
    found = findings(practice.till_talks_to_stranger())
    assert [(f.rule, f.severity) for f in found] == [("till_talks_to_stranger", rules.CRITICAL)]


def test_everyday_traffic_is_quiet():
    assert findings([practice.everyday() for _ in range(400)]) == []
