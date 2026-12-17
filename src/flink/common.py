"""Pieces shared by the Flink jobs (runs inside the Flink containers)."""
import json, os, time

from pyflink.common import Types, WatermarkStrategy, Duration, Time
from pyflink.common.serialization import SimpleStringSchema
from pyflink.common.watermark_strategy import TimestampAssigner
from pyflink.datastream.connectors.kafka import (
    KafkaSource, KafkaOffsetsInitializer, KafkaSink, KafkaRecordSerializationSchema,
    DeliveryGuarantee)
from pyflink.datastream.functions import ProcessWindowFunction
from pyflink.datastream.window import SlidingEventTimeWindows

BOOT = "kafka:19092"          # broker address as seen from inside the compose network
WINDOW_S = int(os.environ.get("SPALAB_WINDOW_S", 600))     # default: 10 min window, 1 min slide
SLIDE_S = int(os.environ.get("SPALAB_SLIDE_S", 60))        # (client-side, read at job build time)
OOO_SECONDS = 1               # watermark out-of-orderness bound
HEADER = "window_end_ms,key,count,weighted,max_produce_wall_ms,emit_wall_ms"


def kafka_source(topic, bounded=False, group="flink"):
    b = (KafkaSource.builder().set_bootstrap_servers(BOOT).set_topics(topic)
         .set_group_id(group).set_starting_offsets(KafkaOffsetsInitializer.earliest())
         .set_value_only_deserializer(SimpleStringSchema()))
    if bounded:
        b = b.set_bounded(KafkaOffsetsInitializer.latest())
    return b.build()


def kafka_sink(topic):
    return (KafkaSink.builder().set_bootstrap_servers(BOOT)
            .set_record_serializer(KafkaRecordSerializationSchema.builder()
                                   .set_topic(topic)
                                   .set_value_serialization_schema(SimpleStringSchema()).build())
            .set_delivery_guarantee(DeliveryGuarantee.AT_LEAST_ONCE).build())


class EventTime(TimestampAssigner):
    # -1 ms: Flink windows are [start, end); the simulator's are (t-W, t]. An event
    # stamped exactly t must belong to the window ENDING at t, so shift it just before t.
    def extract_timestamp(self, value, record_timestamp):
        return value["event_time"] - 1


def parse(stream):
    return stream.map(json.loads)


def assign_event_time(stream):
    """Attach event time + watermarks, then drop the end-of-stream marker
    (it exists only to push the watermark past the last real window)."""
    wm = (WatermarkStrategy.for_bounded_out_of_orderness(Duration.of_seconds(OOO_SECONDS))
          .with_timestamp_assigner(EventTime()))
    return (stream.assign_timestamps_and_watermarks(wm)
            .filter(lambda e: not e.get("eos")))


def with_event_time(stream):
    return assign_event_time(parse(stream))


def fast_bundles_env():
    """PyFlink batches records for up to 1 s before handing them to Python. At 60x
    replay that is a minute of artificial latency, so flush every few ms. Batching
    (instead of one record per bundle) keeps the per-record overhead below the
    modelled service time, so capacity is set by the operator, not by PyFlink."""
    from pyflink.common import Configuration
    from pyflink.datastream import StreamExecutionEnvironment
    conf = Configuration()
    conf.set_string("python.fn-execution.bundle.size", "200")
    conf.set_string("python.fn-execution.bundle.time", "5")
    return StreamExecutionEnvironment.get_execution_environment(conf)


class WindowCount(ProcessWindowFunction):
    """One output row per (window, key): count, weighted count, latest produce time,
    and the wall clock at emit (that is what makes latency measurable)."""
    def process(self, key, context, elements):
        n, w, mx = 0, 0.0, 0
        for e in elements:
            n += 1
            w += e.get("w", 1.0)
            mx = max(mx, e["produce_wall_ms"])
        yield f"{context.window().end},{key},{n},{w},{mx},{int(time.time() * 1000)}"


def windowed_counts(stream):
    return (stream.key_by(lambda e: e["key"], key_type=Types.STRING())
            .window(SlidingEventTimeWindows.of(Time.seconds(WINDOW_S), Time.seconds(SLIDE_S)))
            .process(WindowCount(), Types.STRING()))
