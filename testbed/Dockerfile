FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        iproute2 \
        iputils-ping \
        tcpdump \
        ffmpeg \
        curl \
        ca-certificates \
        jq \
        python3 \
        procps \
        iperf3 \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/moq/bin /data /media
WORKDIR /opt/moq

# Keep the container alive; actual processes are launched by scripts/trial.sh via docker exec
CMD ["sleep", "infinity"]
