#!/bin/sh
# Свой мини-экспортёр вместо стороннего образа: раз в METRICS_INTERVAL секунд
# опрашивает встроенный Stats API xray-core (`xray api statsquery`) и отдаёт
# результат в формате Prometheus через busybox httpd.
set -eu

METRICS_PORT="${METRICS_PORT:-9550}"
METRICS_INTERVAL="${METRICS_INTERVAL:-15}"
API_SERVER="127.0.0.1:10085"
WWW_DIR="/www"
METRICS_FILE="$WWW_DIR/metrics"

log() { echo "[metrics] $*"; }
die() { echo "[metrics] ERROR: $*" >&2; exit 1; }

command -v httpd >/dev/null 2>&1 || die "команда httpd не найдена (нужен пакет busybox-extras в образе)"

mkdir -p "$WWW_DIR"
: > "$METRICS_FILE"

log "HTTP-сервер метрик на :${METRICS_PORT}, обновление раз в ${METRICS_INTERVAL}с"
httpd -p "$METRICS_PORT" -h "$WWW_DIR" || die "httpd не смог стартовать на порту ${METRICS_PORT}"

while true; do
    tmp="${METRICS_FILE}.tmp"
    {
        echo '# HELP xray_traffic_bytes_total Traffic counters exposed by the xray Stats API.'
        echo '# TYPE xray_traffic_bytes_total counter'
        if json="$(xray api statsquery -server="$API_SERVER" -pattern '' 2>/dev/null)" && [ -n "$json" ]; then
            printf '%s' "$json" | jq -r '
                .stat[]? |
                (.name | split(">>>")) as $p |
                select(($p | length) == 4 and $p[2] == "traffic") |
                "xray_traffic_bytes_total{scope=\"\($p[0])\",tag=\"\($p[1])\",direction=\"\($p[3])\"} \(.value // 0)"
            '
            echo '# HELP xray_stats_up Whether the last scrape of the local xray Stats API succeeded.'
            echo '# TYPE xray_stats_up gauge'
            echo 'xray_stats_up 1'
        else
            echo '# HELP xray_stats_up Whether the last scrape of the local xray Stats API succeeded.'
            echo '# TYPE xray_stats_up gauge'
            echo 'xray_stats_up 0'
        fi
    } > "$tmp"
    mv "$tmp" "$METRICS_FILE"
    sleep "$METRICS_INTERVAL"
done
