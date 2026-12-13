"""
Kafka producer/consumer helpers for IndicAgent services.

Version: 2.0.0
Last Updated: 2026-08-03
Status: Current ✅

Provides KafkaConsumerClient, a thin async wrapper around
confluent_kafka's librdkafka-backed Consumer that matches the service
lifecycle patterns established by the existing Redis client usage.

Migrated 2026-08-03 from aiokafka (pure-Python asyncio implementation) to
confluent-kafka (C bindings around librdkafka) for the hot real-time publish path's
throughput/latency ceiling — Redpanda specifically benefits from librdkafka clients.
confluent_kafka.aio.AIOProducer was considered but rejected: its batched async path
drops per-message headers, which would silently break OTel trace propagation on
every published message. Both clients here are hand-rolled asyncio wrappers around
the synchronous librdkafka API instead, preserving full header support.
"""

from __future__ import annotations

import asyncio
import functools
import threading
from collections.abc import AsyncGenerator, Callable

import orjson
import structlog
from confluent_kafka import (
    Consumer,
)
from opentelemetry import context as otel_context
from opentelemetry.propagate import extract

logger = structlog.get_logger(__name__)

# Matches the bounded queue size in KafkaConsumerClient.messages() -- caps how many
# messages cross the consume-thread/event-loop boundary in one run_coroutine_threadsafe
# round trip.
_CONSUME_BATCH_SIZE = 500


async def _put_batch(queue: asyncio.Queue, batch: list) -> None:
    """Awaits queue.put() for each message in one coroutine, so a single
    run_coroutine_threadsafe(...).result() call from the consume thread enqueues the
    whole batch instead of paying one cross-thread round trip per message."""
    for msg in batch:
        await queue.put(msg)


def _run_blocking_loop(
    fn: Callable[[threading.Event], None],
) -> tuple[asyncio.Task, threading.Event]:
    """Launch fn in one dedicated background thread for its whole lifetime (a single
    asyncio.to_thread submission, not one per iteration/poll) -- submitting a fresh
    executor task every tick would flood the shared default thread pool's queue under
    fast polling (confirmed: an unthrottled per-iteration version pathologically grew
    to double-digit GB RSS in testing). fn must loop `while not event.is_set(): ...`.
    Used by KafkaConsumerClient's consume loop.
    """
    stop_event = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(fn, stop_event))
    return task, stop_event


async def _stop_blocking_loop(task: asyncio.Task, stop_event: threading.Event) -> None:
    """Signal a _run_blocking_loop task to exit and wait for it to actually stop."""
    stop_event.set()
    await task


class _KafkaHeadersCarrier:
    """W3C traceparent carrier adapter for librdkafka headers.

    OTel propagators require a carrier with get/set/keys methods.
    confluent_kafka uses list[tuple[str, bytes]] for headers, same as aiokafka —
    this adapter bridges that format to what OTel's propagate API expects.
    """

    def __init__(self) -> None:
        self._headers: dict[str, str] = {}

    def get(self, key: str, default: list[str] | None = None) -> list[str] | None:
        val = self._headers.get(key)
        return [val] if val is not None else default

    def set(self, key: str, value: str) -> None:
        self[key] = value

    def __setitem__(self, key: str, value: str) -> None:
        self._headers[key] = value

    def keys(self) -> list[str]:
        return list(self._headers.keys())


class KafkaConsumerClient:
    """Thin wrapper around confluent_kafka.Consumer (librdkafka) matching current
    service consumption patterns. Every blocking librdkafka call runs via
    asyncio.to_thread to avoid stalling the event loop.
    """

    def __init__(
        self,
        *topics: str,
        bootstrap_servers: str,
        group_id: str,
        auto_offset_reset: str = "latest",
        enable_auto_commit: bool = True,
    ) -> None:
        self._topics = list(topics)
        self._consumer = Consumer(
            {
                "bootstrap.servers": bootstrap_servers,
                "group.id": group_id,
                "auto.offset.reset": auto_offset_reset,
                "enable.auto.commit": enable_auto_commit,
            }
        )

    async def start(self) -> None:
        """Subscribe to topics. Partition assignment happens lazily on first poll()."""
        await asyncio.to_thread(self._consumer.subscribe, self._topics)

    async def stop(self) -> None:
        """Commit pending offsets (if auto-commit), leave consumer group, and close."""
        await asyncio.to_thread(self._consumer.close)

    async def commit(self) -> None:
        """Manually commit offsets for all assigned partitions.

        Only relevant when enable_auto_commit=False.
        """
        await asyncio.to_thread(self._consumer.commit)

    def _consume_loop_blocking(
        self,
        loop: asyncio.AbstractEventLoop,
        queue: asyncio.Queue,
        stop_event: threading.Event,
    ) -> None:
        """Runs entirely in one dedicated background thread for messages()'s whole
        lifetime (a single asyncio.to_thread submission, not one per message) —
        submitting a fresh executor task per poll() call would flood the shared
        default thread pool's queue under high consume throughput, the same failure
        mode fixed in the former producer's poll loop.

        Batch-polls via consume() rather than one message per poll() call: pushing
        each message across the thread boundary individually means paying a full
        run_coroutine_threadsafe round trip (schedule + block-and-wait) per message
        on the path this whole migration exists to speed up. Handing a whole batch
        across in one round trip amortizes that cost over up to _CONSUME_BATCH_SIZE
        messages instead. queue.put() on a full queue still blocks this thread
        (via .result()), so backpressure against a slow consumer is preserved —
        just applied per-batch instead of per-message.
        """
        consumer = self._consumer
        while not stop_event.is_set():
            batch = consumer.consume(num_messages=_CONSUME_BATCH_SIZE, timeout=1.0)
            if not batch:
                continue
            asyncio.run_coroutine_threadsafe(_put_batch(queue, batch), loop).result()

    async def messages(self) -> AsyncGenerator[tuple[str, str | None, dict]]:
        """Yield (topic, key, payload_dict) tuples from subscribed topics.

        Yields:
            A 3-tuple of:
              - topic (str): The Kafka topic the message arrived on.
              - key (str | None): Decoded message key (e.g. "ES:1m"), or None if no key.
              - payload (dict): Decoded JSON payload dict.
        """
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=_CONSUME_BATCH_SIZE)
        consume_task, stop_event = _run_blocking_loop(
            functools.partial(self._consume_loop_blocking, loop, queue)
        )
        try:
            while True:
                msg = await queue.get()
                if msg.error():
                    logger.error("Kafka consumer error", error=str(msg.error()))
                    continue

                topic = msg.topic()
                key = msg.key().decode() if msg.key() else None
                try:
                    payload = orjson.loads(msg.value())
                except Exception as e:
                    raw_value = msg.value()
                    logger.error(
                        "Kafka message decode failed",
                        topic=topic,
                        key=key,
                        value_type=type(raw_value).__name__,
                        error=str(e),
                        value_preview=raw_value[:200] if raw_value else None,
                    )
                    continue

                # Extract trace context from Kafka headers (no-op if no traceparent)
                carrier = _KafkaHeadersCarrier()
                for header_key, header_val in msg.headers() or []:
                    carrier.set(header_key, header_val.decode())
                ctx = extract(carrier)
                token = otel_context.attach(ctx)
                try:
                    yield topic, key, payload
                finally:
                    otel_context.detach(token)
        finally:
            await _stop_blocking_loop(consume_task, stop_event)
