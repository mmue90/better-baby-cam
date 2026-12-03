FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-aiohttp coturn ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 relay && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin relay
WORKDIR /app
COPY signaling/relay.py /app/relay.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8443/tcp 3478/tcp 3478/udp 5349/tcp 49160-49259/udp
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python3","/app/relay.py","health"]
ENTRYPOINT ["python3","/app/relay.py"]
