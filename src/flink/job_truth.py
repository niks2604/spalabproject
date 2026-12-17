"""Ground-truth job: every event counted, no shedding, no capacity limit.

    docker exec jobmanager flink run -py /opt/jobs/job_truth.py -pyfs /opt/jobs/common.py
"""
import argparse
from pyflink.common import WatermarkStrategy
from pyflink.datastream import StreamExecutionEnvironment
from common import kafka_source, kafka_sink, with_event_time, windowed_counts

ap = argparse.ArgumentParser()
ap.add_argument("--topic", default="events")
ap.add_argument("--out", default="flink_truth")
ap.add_argument("--bounded", action="store_true", help="read what is in the topic now, then finish")
args = ap.parse_args()

env = StreamExecutionEnvironment.get_execution_environment()
env.set_parallelism(1)
raw = env.from_source(kafka_source(args.topic, args.bounded, "truth"),
                      WatermarkStrategy.no_watermarks(), "events")
windowed_counts(with_event_time(raw)).sink_to(kafka_sink(args.out))
env.execute("truth")
