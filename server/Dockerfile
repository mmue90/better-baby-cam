# Nur der Build-Stage benötigt Compiler und Git.
FROM debian:trixie-slim AS coturn-build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git g++ make pkg-config libevent-dev libssl-dev libsqlite3-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
# Fester Upstream-Release und überprüfter Commit; kein bewegliches master/latest.
RUN git init && git remote add origin https://github.com/coturn/coturn.git \
    && git fetch --depth=1 origin refs/tags/4.19.2:refs/tags/4.19.2 \
    && git checkout --detach refs/tags/4.19.2 \
    && test "$(git rev-parse HEAD)" = "32d62f3be6180bd9e870e5d5bb4c047075b4627c" \
    && CFLAGS="-O2" TURN_NO_PQ=1 TURN_NO_MYSQL=1 TURN_NO_MONGO=1 TURN_NO_HIREDIS=1 \
       TURN_NO_PROMETHEUS=1 TURN_NO_SYSTEMD=1 TURN_NO_SCTP=1 \
       ./configure --prefix=/usr/local --disable-rpath \
    && make -j2 bin/turnserver bin/turnutils_stunclient \
    && strip bin/turnserver bin/turnutils_stunclient

FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-aiohttp ca-certificates libatomic1 libevent-core-2.1-7t64 \
    libevent-extra-2.1-7t64 libevent-openssl-2.1-7t64 libevent-pthreads-2.1-7t64 \
    libevent-2.1-7t64 libssl3t64 libsqlite3-0 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 relay && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin relay
COPY --from=coturn-build /src/bin/turnserver /src/bin/turnutils_stunclient /usr/local/bin/
COPY --from=coturn-build /src/LICENSE /usr/share/licenses/coturn/LICENSE
RUN turnserver --version 2>&1 | grep -Fx '4.19.2'
LABEL io.github.mmue90.better-baby-cam.coturn.version="4.19.2" \
      io.github.mmue90.better-baby-cam.coturn.revision="32d62f3be6180bd9e870e5d5bb4c047075b4627c"
WORKDIR /app
COPY signaling/relay.py /app/relay.py
COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/better-baby-cam-relay/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8443/tcp 3478/tcp 3478/udp 5349/tcp 49160-49259/udp
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["python3","/app/relay.py","health"]
ENTRYPOINT ["python3","/app/relay.py"]
