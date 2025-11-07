import os
import time
import logging
from typing import Generator, Iterable

from kafka import KafkaProducer, KafkaConsumer

logger = logging.getLogger(__name__)


BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")


def get_producer() -> KafkaProducer:
    return KafkaProducer(bootstrap_servers=BOOTSTRAP_SERVERS, linger_ms=10, api_version_auto_timeout_ms=30000)


def get_consumer(topic: str, group_id: str) -> KafkaConsumer:
    return KafkaConsumer(
        topic,
        bootstrap_servers=BOOTSTRAP_SERVERS,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        consumer_timeout_ms=300000,  # 5 minutes timeout for large videos
        max_poll_records=128,
        fetch_min_bytes=1,
        fetch_max_wait_ms=1000,
    )


def produce_chunks(topic: str, chunks: Iterable[bytes]) -> None:
    producer = get_producer()
    try:
        chunk_count = 0
        for chunk in chunks:
            future = producer.send(topic, chunk)
            chunk_count += 1
            # Wait for send to complete to ensure messages are sent
            future.get(timeout=10)
        producer.flush()
        logger.info(f"Produced {chunk_count} chunks to topic {topic}")
        # Give Kafka a moment to make messages available
        time.sleep(0.5)
    except Exception as e:
        logger.error(f"Error in produce_chunks: {e}")
        raise
    finally:
        producer.close()


def consume_chunks(topic: str, group_id: str) -> Generator[bytes, None, None]:
    consumer = get_consumer(topic, group_id)
    try:
        # Wait for messages to be available (producer should have finished)
        time.sleep(1.0)
        
        # Read all messages until timeout
        message_count = 0
        for msg in consumer:
            if msg.value:
                message_count += 1
                yield msg.value
        
        logger.info(f"Consumed {message_count} messages from topic {topic}")
        
        if message_count == 0:
            logger.warning(f"No messages consumed from topic {topic}")
    except Exception as e:
        logger.error(f"Error in consume_chunks: {e}")
        raise
    finally:
        consumer.close()


