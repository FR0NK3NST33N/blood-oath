FROM ubuntu:24.04 AS compiler
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates clang curl git && rm -rf /var/lib/apt/lists/*
RUN set -eu; case "$TARGETARCH" in \
    arm64) arch=arm64; sum=0a743a752bc9577bb88f3b4a73ca159025f5397d893754c868adaec1799b280c ;; \
    amd64) arch=x86_64; sum=84c56ebaf9043debfb346ecb1e1463bfe58f95ad533884f2b26b890d7d7d91c7 ;; \
    *) exit 1 ;; esac; \
    curl -fsSL --retry 3 "https://github.com/anomalyco/blood/releases/download/v0.0.20/blood-0.0.20-linux-${arch}.tar.gz" -o /tmp/blood.tar.gz; \
    echo "$sum  /tmp/blood.tar.gz" | sha256sum -c -; \
    mkdir /opt/blood; tar -xzf /tmp/blood.tar.gz -C /opt/blood; \
    ln -s "$(find /opt/blood -type f -name blood -print -quit)" /usr/local/bin/blood; blood --version
WORKDIR /src

RUN mkdir /notices && cp /opt/blood/LICENSE /opt/blood/THIRD-PARTY-NOTICES.md /opt/blood/UNICODE-LICENSE.txt /notices/

FROM compiler AS build
COPY workspace.blood package.lock ./
COPY packages/oath/*.blood packages/oath/
COPY apps/server/*.blood apps/server/
COPY apps/playground/*.blood apps/playground/
COPY apps/admin/*.blood apps/admin/
COPY examples/blood-api/*.blood examples/blood-api/
COPY examples/mcp/*.blood examples/mcp/
RUN --mount=type=tmpfs,target=/src/.blood blood pkg fetch && blood pkg fetch --frozen && BLOOD_CPU=generic blood build oathserver.main --release -o /usr/local/bin/oath

FROM ubuntu:24.04
COPY --from=compiler /usr/bin/openssl /usr/bin/openssl
RUN /usr/bin/openssl version
COPY --from=compiler /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
LABEL org.opencontainers.image.source="https://github.com/FR0NK3NST33N/blood-oath" \
      org.opencontainers.image.licenses="MIT"
COPY LICENSE /usr/share/doc/blood-oath/LICENSE
COPY --from=compiler /notices/ /usr/share/doc/blood-oath/blood/
RUN mkdir /data && chown 10001:10001 /data
COPY --from=build /usr/local/bin/oath /usr/local/bin/oath
COPY apps/server/container.json /etc/oath.json
USER 10001:10001
VOLUME ["/data"]
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s CMD bash -ec 'exec 3<>/dev/tcp/127.0.0.1/8787; printf "GET /readyz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n" >&3; read -r proto status rest <&3; test "$status" = 204'
ENTRYPOINT ["/usr/local/bin/oath"]
CMD ["serve", "--config", "/etc/oath.json"]
