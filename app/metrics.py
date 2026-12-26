"""Expose the local Xray Stats API in Prometheus text format."""

import json
import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.getenv('METRICS_PORT', '9550'))
INTERVAL = float(os.getenv('METRICS_INTERVAL', '15'))
HEADER = """# HELP xray_stats_up Whether the last Xray Stats API request succeeded.
# TYPE xray_stats_up gauge
# HELP xray_traffic_bytes_total Traffic counters from the Xray Stats API.
# TYPE xray_traffic_bytes_total counter
"""
OFFLINE = (HEADER + 'xray_stats_up 0\n').encode()
snapshot = OFFLINE


def collect():
    output = subprocess.check_output(
        ['xray', 'api', 'statsquery', '-server=127.0.0.1:10085', '-pattern', ''],
        stderr=subprocess.DEVNULL, timeout=5)
    lines = [HEADER, 'xray_stats_up 1\n']
    for item in json.loads(output).get('stat', []):
        parts = item['name'].split('>>>')
        if len(parts) != 4 or parts[2] != 'traffic':
            continue
        scope, tag, _, direction = map(lambda value: json.dumps(value, ensure_ascii=False), parts)
        value = int(item.get('value', 0))
        lines.append(f'xray_traffic_bytes_total{{scope={scope},tag={tag},direction={direction}}} {value}\n')
    return ''.join(lines).encode()


def update():
    global snapshot
    while True:
        try:
            snapshot = collect()
        except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            snapshot = OFFLINE
        time.sleep(INTERVAL)


class MetricsHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != '/metrics':
            self.send_error(404)
            return
        body = snapshot
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    do_HEAD = do_GET


if __name__ == '__main__':
    if INTERVAL <= 0:
        raise SystemExit('METRICS_INTERVAL must be positive')
    server = ThreadingHTTPServer(('0.0.0.0', PORT), MetricsHandler)
    threading.Thread(target=update, daemon=True).start()
    server.serve_forever()
