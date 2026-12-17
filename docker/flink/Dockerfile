# syntax=docker/dockerfile:1
# Flink image with Python + PyFlink + Kafka connector, so PyFlink jobs can run on the cluster.
FROM flink:1.18.1-java11

# pemja (a PyFlink dependency) has no arm64 wheel: it compiles against JDK headers.
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-pip python3-dev \
      build-essential openjdk-11-jdk-headless \
 && ln -sf /usr/bin/python3 /usr/bin/python \
 && ln -s /usr/lib/jvm/java-11-openjdk-$(dpkg --print-architecture)/include ${JAVA_HOME}/include \
 && rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/pip \
    pip3 install --default-timeout=180 --retries 10 apache-flink==1.18.1

# Kafka connector (version matches Flink 1.18)
RUN wget -q -P /opt/flink/lib/ \
    https://repo1.maven.org/maven2/org/apache/flink/flink-sql-connector-kafka/3.1.0-1.18/flink-sql-connector-kafka-3.1.0-1.18.jar
