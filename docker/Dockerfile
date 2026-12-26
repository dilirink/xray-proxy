FROM alpine:latest

ARG XRAY_VERSION=26.7.28

RUN apk add --no-cache \
    curl \
    jq \
    python3 \
    ca-certificates \
    bash \
    unzip \
    busybox-extras \
    && update-ca-certificates

RUN curl -fsSL \
    "https://github.com/XTLS/Xray-core/releases/download/v${XRAY_VERSION}/Xray-linux-64.zip" \
    -o /tmp/xray.zip && \
    unzip /tmp/xray.zip xray -d /usr/local/bin/ && \
    chmod +x /usr/local/bin/xray && \
    rm /tmp/xray.zip && \
    mkdir -p /etc/xray /var/log/xray

COPY docker/entrypoint.sh /entrypoint.sh
COPY app/generate_config.py /generate_config.py
COPY app/panel.py /panel.py
COPY app/web/index.html /index.html
COPY app/web/panel.css /panel.css
COPY app/web/panel.js /panel.js
COPY docker/xray-metrics.sh /xray-metrics.sh

RUN chmod +x /entrypoint.sh /xray-metrics.sh

ENTRYPOINT ["/entrypoint.sh"]