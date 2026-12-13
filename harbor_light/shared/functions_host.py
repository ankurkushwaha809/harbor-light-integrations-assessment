"""A tiny stand-in for the Azure Functions runtime's queue trigger.

In Azure, a queue-triggered function is invoked once per message. If the function
raises, the message becomes visible again and is retried; after 5 failed attempts
the runtime moves it to <queue>-poison. This drains a queue the same way.
"""
from shared.log import get_logger
from shared.storage import QueueClient

MAX_DEQUEUE_COUNT = 5
log = get_logger("functions_host")


def drain_queue(queue_name, handler):
    q = QueueClient(queue_name)
    while True:
        msg = q.receive_message()
        if msg is None:
            return
        try:
            handler(msg.content)
            q.delete_message(msg)
        except Exception as e:  # noqa: BLE001 - mirrors the runtime's behaviour
            log.warning("%s: message %s failed (attempt %s): %s", queue_name, msg.id, msg.dequeue_count, e)
            if msg.dequeue_count >= MAX_DEQUEUE_COUNT:
                q.move_to_poison(msg)
