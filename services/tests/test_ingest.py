import pytest

from watchpost import bus, practice


def post(client, *events):
    return client.post("/v1/events", json={"events": list(events)})


def test_good_events_are_accepted_and_bad_ones_explained(sender):
    good = practice.everyday()
    answer = post(sender, good, {"kind": "sign_in"}, good | {"kind": "coffee"}, good | {"extra": 1})
    assert answer.status_code == 202
    body = answer.json()
    assert body["accepted"] == 1 and [r["index"] for r in body["rejected"]] == [1, 2, 3]
    assert "coffee" in body["rejected"][1]["reason"]


@pytest.mark.parametrize("seconds_ago", [8 * 24 * 3600, -3600])
def test_impossible_times_are_refused(sender, seconds_ago):
    till = practice.event("connection", seconds_ago, till="till-1", destination="x.test", sent_bytes=1)
    assert "last 7 days" in post(sender, till).json()["rejected"][0]["reason"]


def test_an_unknown_key_is_refused(sender):
    sender.headers["X-Api-Key"] = "wrong"
    assert post(sender, practice.everyday()).status_code == 401


def test_a_batch_has_a_limit(sender):
    assert post(sender, *[practice.everyday()] * 501).status_code == 422


def test_when_kafka_does_not_confirm_the_sender_is_told_to_try_again(sender, monkeypatch):
    def broken(*_):
        raise bus.NotDelivered("no")

    monkeypatch.setattr(bus, "send", broken)
    answer = post(sender, practice.everyday())
    assert answer.status_code == 503 and answer.headers["retry-after"] == "5"
