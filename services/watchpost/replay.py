"""After a fix, sends the dead letters through again. Run: python -m watchpost.replay (add --list to only look)"""

import json
import sys

from confluent_kafka import Consumer, TopicPartition

from . import bus
from .config import settings


def replay(only_list: bool = False) -> int:
    consumer = Consumer(
        {"bootstrap.servers": settings.kafka, "group.id": settings.prefix + "replay", "enable.auto.commit": False}
    )
    try:
        place = TopicPartition(settings.prefix + "dead", 0)
        # Read to where the topic ends now. Letters that fail again are added after that, so this always finishes.
        first, end = consumer.get_watermark_offsets(place, timeout=10)
        place.offset = max(first, consumer.committed([place], timeout=10)[0].offset)
        count = end - place.offset
        consumer.assign([place])
        for _ in range(count):
            message = consumer.poll(10)
            if message is None or message.error():
                raise SystemExit("Kafka stopped answering. Run this again: it carries on from here.")
            note = json.loads(message.value())
            print(f"{note['topic']} {note['key']}: {note['error']}")
            if not only_list:
                headers = {k: v.decode() for k, v in message.headers() or []}
                bus.send(note["topic"], [(note["key"], json.loads(note["value"]))], trace=headers.get("trace_id"))
                consumer.commit(message, asynchronous=False)
        return count
    finally:
        consumer.close()


if __name__ == "__main__":
    only_list = "--list" in sys.argv
    print(replay(only_list), "waiting" if only_list else "sent again")
